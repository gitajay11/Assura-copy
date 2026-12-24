"""Console API + state machine + audit, end to end on the synthetic packets (offline, from the LLM cache)."""
import pytest

from app.schemas import ClaimState
from app.tracker import ALLOWED, IllegalTransition, check_transition, tracker
from helpers import files_of, hospital_headers, insurer_headers, raise_claim


@pytest.fixture
def hosp(client):
    return hospital_headers(client, "sunrise")


@pytest.fixture
def ins(client):
    return insurer_headers(client, "arogya")


def actions(c, ins, cid):
    return [(a["action"], a["before"], a["after"]) for a in c.get(f"/claims/{cid}/audit", headers=ins).json()]


def test_clean_claim_flows_to_reviewer_queue_with_full_audit(client, hosp, ins):
    assert raise_claim(client, hosp, "p01").status_code == 201
    d = client.get("/claims/1", headers=ins).json()
    assert d["state"] == "REVIEWER_QUEUE" and d["owner"] == "Reviewer"
    assert d["recommendation"] == "APPROVE" and d["patient"] == "Anita Deshmukh"
    assert len(d["rule_results"]) == 12 and d["rule_results"][0]["clause_text"]
    steps = [(b, a) for act, b, a in actions(client, ins, 1) if act == "state_change"]
    assert steps == [("SUBMITTED", "DOCS_CHECK"), ("DOCS_CHECK", "AI_REVIEW"), ("AI_REVIEW", "REVIEWER_QUEUE")]
    assert d["tracker"]["stages"][2]["status"] == "current"      # Reviewer
    assert "AI review" not in [s["label"] for s in d["tracker"]["stages"]]   # the automatic AI step is not a stage of its own


def test_missing_document_goes_to_hospital_and_resubmission_resumes(client, hosp, ins):
    d = raise_claim(client, hosp, "p07", skip=("discharge_summary",)).json()
    cid = d["id"]
    assert d["state"] == "AWAITING_HOSPITAL" and d["owner"] == "Hospital"
    assert "discharge summary" in d["pending_action"]
    assert ("state_change", "DOCS_CHECK", "INCOMPLETE") in actions(client, ins, cid)
    assert d["messages"][0]["text"]
    summary = [f for f in files_of("p07") if f[1][0].startswith("discharge")]
    d2 = client.post(f"/hospital/claims/{cid}/documents", headers=hosp, files=summary).json()
    assert d2["state"] == "REVIEWER_QUEUE"
    full = client.get(f"/claims/{cid}", headers=ins).json()
    assert full["recommendation"] == "PARTIAL" and full["evaluation"]["decision"]["breakdown"]["payable"] == 65067


def test_insurer_can_also_add_documents_only_while_awaiting_the_hospital(client, hosp, ins):
    raise_claim(client, hosp, "p01")
    assert client.post("/claims/1/documents", headers=ins, files=files_of("p01")[:1]).status_code == 400


def test_reviewer_approves_then_settles_and_audit_names_the_account(client, hosp, ins):
    raise_claim(client, hosp, "p01")
    d = client.post("/claims/1/decision", headers=ins, json={"action": "approve", "reviewer": "Dr. Rao"}).json()
    assert d["state"] == "APPROVED" and d["evaluation"]["final"]["payable"] == 89480
    d = client.post("/claims/1/settle", headers=ins).json()
    assert d["state"] == "SETTLEMENT" and d["tracker"]["stages"][4]["status"] == "done"
    assert any(a["actor"] == "reviewer:Dr. Rao (assura@arogyashield.com)" for a in d["audit"])
    assert client.post("/claims/1/settle", headers=ins).status_code == 400


def test_overriding_the_ai_needs_a_reason_and_is_audited(client, hosp, ins):
    raise_claim(client, hosp, "p01")
    r = client.post("/claims/1/decision", headers=ins, json={"action": "reject", "reviewer": "x"})
    assert r.status_code == 400 and "reason" in r.json()["detail"]
    r = client.post("/claims/1/decision", headers=ins,
                    json={"action": "reject", "reviewer": "x", "reason": "suspected fraud"})
    assert r.json()["state"] == "REJECTED"
    assert any(a == "override" for a, _, _ in actions(client, ins, 1))


def test_query_goes_back_to_hospital(client, hosp, ins):
    raise_claim(client, hosp, "p13")
    assert client.post("/claims/1/decision", headers=ins, json={"action": "query", "reviewer": "r"}).status_code == 400
    d = client.post("/claims/1/decision", headers=ins,
                    json={"action": "query", "reviewer": "r", "query_text": "Why 7 nights?"}).json()
    assert d["state"] == "AWAITING_HOSPITAL"
    assert d["pending_action"] == "Hospital to answer query: Why 7 nights?"
    assert any(m["text"].startswith("Query on claim") for m in d["messages"])


def test_duplicate_claim_detected_across_submissions(client, hosp, ins):
    raise_claim(client, hosp, "p01")
    raise_claim(client, hosp, "p14")
    d = client.get("/claims/2", headers=ins).json()
    assert d["recommendation"] == "REJECT" and any(f["kind"] == "DUPLICATE" for f in d["flags"])
    assert d["state"] == "REVIEWER_QUEUE"      # AI never finalizes a rejection


def test_list_filter_404_and_bad_upload(client, hosp, ins):
    raise_claim(client, hosp, "p01")
    assert len(client.get("/claims", headers=ins).json()) == 1
    assert client.get("/claims?state=APPROVED", headers=ins).json() == []
    assert client.get("/claims/999", headers=ins).status_code == 404
    bad = client.post("/hospital/claims", headers=hosp, data={"provider": "arogya", "policy_no": "ASR-HLT-24-0101"},
                      files=[("files", ("x.exe", b"MZ"))])
    assert bad.status_code == 400


def test_demo_packets_are_scoped_to_the_providers_own_policies(client, ins):
    mine = client.get("/demo/packets", headers=ins).json()
    assert mine and all(m["provider"] == "arogya" for m in mine)
    assert client.post("/demo/packets/p02/submit", headers=ins).status_code == 403      # p02 is a Jeevan policy
    d = client.post("/demo/packets/p01/submit", headers=ins).json()
    assert d["recommendation"] == "APPROVE" and d["provider"] == "arogya"
    doc = d["documents"][0]
    assert client.get(f"/claims/{d['id']}/documents/{doc['id']}/file", headers=ins).status_code == 200
    assert client.get(f"/claims/{d['id']}/documents/{doc['id']}/file").status_code == 401   # a bare link is refused
    # the hospital that owns the sample sees it in its own portal
    sunrise = hospital_headers(client, "sunrise")
    assert [c["id"] for c in client.get("/hospital/claims", headers=sunrise).json()] == [d["id"]]


def test_state_machine_forbids_skips():
    check_transition(ClaimState.REVIEWER_QUEUE, ClaimState.APPROVED)
    for cur, new in [(ClaimState.SUBMITTED, ClaimState.APPROVED), (ClaimState.REJECTED, ClaimState.APPROVED),
                     (ClaimState.AI_REVIEW, ClaimState.APPROVED)]:
        with pytest.raises(IllegalTransition):
            check_transition(cur, new)
    assert all(s in ALLOWED for s in ClaimState)


def test_overdue_claim_explains_the_delay():
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    t = tracker(ClaimState.AWAITING_HOSPITAL, now - timedelta(days=3), ["id_proof"], "", now)
    assert "Overdue by 3 day(s)" in t["delay_reason"] and "id proof" in t["delay_reason"]


def test_the_same_stay_on_another_policy_goes_to_the_reviewer():
    from app.engine.aggregate import duplicate_claim_flag
    from app.schemas import Claim

    c = Claim.model_construct(policy_no="ASR-HLT-26-5003", admission_date="2026-12-25", hospital="Sunrise",
                              patient_name="Sakthi Barathan", patient_dob="1994-01-15")
    prior = dict(claim_id=4, policy_no="ASR-HLT-26-5002", admission_date="2026-12-25", hospital="Sunrise",
                 patient_name="SAKTHI  Barathan", patient_dob="1994-01-15")
    f = duplicate_claim_flag(c, [prior])
    assert f.severity == "high" and "claim 4 under another policy" in f.message and "earlier claim" not in f.message
    assert duplicate_claim_flag(c, [{**prior, "patient_dob": "1990-01-01"}]) is None      # a namesake
    assert duplicate_claim_flag(c, [{**prior, "admission_date": "2026-12-26"}]) is None   # another stay
