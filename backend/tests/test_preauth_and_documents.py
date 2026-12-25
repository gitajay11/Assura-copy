"""New document types (prescription incl. handwritten, lab report, policy schedule) and the pre-authorization flow.
Everything runs offline from the committed LLM cache."""
import json

import pytest
from sqlmodel import Session

from app import claims, models
from app.config import settings
from app.engine.aggregate import evaluate
from app.engine.refdata import load
from app.extract.pipeline import process_packet
from app.models import ClaimRow
from app.schemas import ClaimType, DocType
from helpers import PACKETS, hospital_headers, insurer_headers, packet, patient_headers, raise_packet

PRE = sorted(p.name[:3] for p in PACKETS.glob("q*"))


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(settings, "llm_offline", True)


def drug_key(name):
    return next(w for w in name.lower().replace(".", " ").split() if len(w) > 4 and w not in ("saline",))


# ------------------------------------------------------------------ extraction of the new document types
def test_handwritten_prescription_is_read_by_the_vision_model():
    truth, folder = packet("p18")
    pe = process_packet(folder)
    rx = pe.docs["prescription"]
    assert rx.method == "vision" and rx.classified_by == "llm"                         # a JPG with no text layer
    read = " ".join(i["name"] for i in rx.items).lower()
    for m in truth["documents"]["prescription"]["medications"]:
        assert drug_key(m["name"]) in read, m["name"]                                  # every drug was recovered
    assert rx.fields["patient_name"].value == "Rahul Verma"
    assert max(f.confidence for f in rx.fields.values()) <= 0.75                       # scan confidence cap still applies
    assert [d["name"] for d in truth["documents"]["prescription"]["medications"]] and len(rx.items) == 5


def test_lab_report_and_policy_schedule_are_extracted_into_the_claim():
    truth, folder = packet("p18")
    pe = process_packet(folder)
    assert pe.docs["lab_report"].fields["impression"].value == truth["documents"]["lab_report"]["impression"]
    assert pe.claim.lab_tests == [t["name"] for t in truth["documents"]["lab_report"]["tests"]]
    pol = pe.docs["policy"].fields
    want = truth["documents"]["policy"]
    assert pol["policy_no"].value == want["policy_no"] and pol["holder_name"].value == want["holder_name"]
    assert pol["sum_insured"].value == want["sum_insured"] and pol["period_end"].value == want["period_end"]
    assert pe.claim.policy_no == want["policy_no"] and not pe.conflicts                  # all documents agree
    assert "WBC" in pe.claim.clinical_evidence and "appendicitis" in pe.claim.clinical_evidence.lower()


def test_typed_prescription_feeds_the_medication_list():
    pe = process_packet(packet("p19")[1])
    assert [drug_key(m) for m in pe.claim.medications][:4] == ["ceftriaxone", "pantoprazole", "ondansetron", "tramadol"]


# ------------------------------------------------------------------ the planted scenarios
def test_unjustified_admission_is_caught_by_the_necessity_check():
    ev = evaluate(process_packet(packet("p17")[1]))
    (f,) = [f for f in ev.flags if f.kind.value == "MEDICAL_NECESSITY"]
    assert f.severity == "high" and "LOS001" in f.evidence and ev.decision.recommendation.value == "QUERY"


def test_a_clean_multi_format_packet_needs_no_reviewer():
    ev = evaluate(process_packet(packet("p18")[1]))
    assert ev.flags == [] and not ev.decision.needs_reviewer and ev.decision.recommendation.value == "APPROVE"


def test_unprescribed_drug_and_policy_document_mismatch_are_flagged():
    b = evaluate(process_packet(packet("p19")[1]))
    assert [f.message.split(" (")[0] for f in b.flags] == ["Inj. Meropenem 1g"]
    m = evaluate(process_packet(packet("p20")[1]))
    (f,) = m.flags
    assert f.kind.value == "MISMATCH" and "3,00,000" in f.evidence and "5,00,000" in f.evidence
    assert m.decision.recommendation.value == "QUERY"


# ------------------------------------------------------------------ pre-authorization scenarios (engine level)
@pytest.mark.parametrize("pid", PRE)
def test_preauth_packets_match_ground_truth(pid):
    truth, folder = packet(pid)
    exp = truth["expected"]
    ev = evaluate(process_packet(folder), ClaimType.PREAUTH)
    d = ev.decision
    assert truth["claim_type"] == "preauth" and d.recommendation.value == exp["recommendation"]
    assert d.needs_reviewer == exp["needs_reviewer"] and ev.next_state.value == exp["expected_state"]
    assert ev.missing_docs == exp["missing_docs"]
    assert {f.kind.value for f in ev.flags} == set(exp["flag_kinds"])
    assert {r.rule_id for r in ev.rule_results if r.status.value == "FAIL"} == set(exp["rules_failed"])
    if exp["money"]:
        assert d.breakdown.claimed == exp["money"]["claimed"] and abs(d.breakdown.payable - exp["money"]["payable"]) <= 1
    else:
        assert d.breakdown is None


def test_preauth_needs_only_the_preauth_form_and_the_id():
    ev = evaluate(process_packet(packet("q01")[1]), ClaimType.PREAUTH)
    assert ev.missing_docs == [] and "bill" not in process_packet(packet("q01")[1]).docs
    assert all(r.status.value == "PASS" for r in ev.rule_results)


# ------------------------------------------------------------------ pre-authorization through the real portals
def test_preauth_lifecycle_through_hospital_insurer_and_patient(client):
    hosp = hospital_headers(client, "sunrise")
    ins = insurer_headers(client, load().policies[packet("q01")[0]["claim"]["policy_no"]]["provider"])
    d = raise_packet(client, hosp, "q01").json()
    assert d["claim_type"] == "preauth" and d["state"] == "REVIEWER_QUEUE" and d["estimated_cost"] == 86000
    assert len(d["tracker"]["stages"]) == 4 and d["tracker"]["stages"][-1]["label"] == "Authorization decision"
    detail = client.get("/claims/1", headers=ins).json()
    assert detail["claim_type"] == "preauth" and "Cashless limit Rs. 86,000" in detail["evaluation"]["decision"]["explanation"]
    r = client.post("/claims/1/decision", headers=ins, json={"action": "approve", "reviewer": "r"}).json()
    assert r["state"] == "APPROVED" and "cashless limit 86,000 rupees" in r["pending_action"]
    assert "Raise the discharge claim" in r["pending_action"]
    assert client.post("/claims/1/settle", headers=ins).status_code == 400            # nothing to settle yet
    h = client.get("/hospital/claims/1", headers=hosp).json()
    assert h["breakdown"]["payable"] == 86000 and h["tracker"]["delay_reason"] == ""
    assert h["tracker"]["stages"][-1]["status"] == "done"


def test_preauth_missing_document_goes_back_to_the_hospital(client):
    d = raise_packet(client, hospital_headers(client, "lotus"), "q02").json()
    assert d["state"] == "AWAITING_HOSPITAL" and "id proof" in d["pending_action"]


def test_a_preauth_and_a_discharge_claim_for_the_same_admission_are_not_duplicates(client):
    hosp = hospital_headers(client, "sunrise")
    raise_packet(client, hosp, "p01")                                    # discharge claim
    with Session(models.engine) as s:
        row = claims.create_claim(s, {"bill.pdf": b"%PDF"}, ClaimType.PREAUTH, submitted_by="x", provider="arogya",
                                  declared_policy_no="ASR-HLT-24-0101")
        row.policy_no = "ASR-HLT-24-0101"
        s.add(row)
        s.commit()
        assert claims._prior_claims(s, row, "ASR-HLT-24-0101") == []     # the earlier claim is a different type
        later = claims.create_claim(s, {"bill.pdf": b"%PDF"}, ClaimType.DISCHARGE, submitted_by="x", provider="arogya",
                                    declared_policy_no="ASR-HLT-24-0101")
        assert [p["claim_id"] for p in claims._prior_claims(s, later, "ASR-HLT-24-0101")] == [1]


# ------------------------------------------------------------------ patient sees an estimate before the decision
def test_patient_sees_a_labelled_estimate_before_approval_and_the_real_amounts_after(client):
    hosp, ins = hospital_headers(client, "sunrise"), insurer_headers(client, "arogya")
    raise_packet(client, hosp, "p01")                                    # Anita: AI says approve, 89,480
    raise_packet(client, hosp, "p05")                                    # Kavita: AI says reject -> no estimate
    anita, kavita = patient_headers(client, "anita"), patient_headers(client, "kavita")
    c = client.get("/patient/me/claims", headers=anita).json()[0]
    assert c["payable"] is None and c["estimate"]["payable"] == 89480 and c["estimate"]["patient_owes"] == 1150
    assert {x["clause_id"] for x in c["estimate"]["disallowed"]} == {"8.1"}
    assert client.get("/patient/me/claims/1", headers=anita).json()["estimate"]["payable"] == 89480
    assert client.get("/patient/me/claims", headers=kavita).json()[0]["estimate"] is None
    client.post("/claims/1/decision", headers=ins, json={"action": "approve", "reviewer": "r"})
    c = client.get("/patient/me/claims", headers=anita).json()[0]
    assert c["estimate"] is None and c["payable"] == 89480                # now final, no longer an estimate


def test_the_estimate_never_exposes_the_ai_recommendation_or_internal_scores(client):
    raise_packet(client, hospital_headers(client, "sunrise"), "p01")
    d = client.get("/patient/me/claims/1", headers=patient_headers(client, "anita")).json()
    text = json.dumps(d).lower()
    assert "recommendation" not in text and "risk" not in text and "confidence" not in text


# ------------------------------------------------------------------ delay reasons
def test_an_overdue_claim_shows_the_reason_to_hospital_and_patient(client):
    from datetime import datetime, timedelta, timezone
    hosp = hospital_headers(client, "sunrise")
    from helpers import raise_claim
    raise_claim(client, hosp, "p04")                                     # Vikram: waiting on the hospital for documents
    with Session(models.engine) as s:
        row = s.get(ClaimRow, 1)
        row.sla_due_at = datetime.now(timezone.utc) - timedelta(days=3, hours=3)
        s.add(row)
        s.commit()
    want = "Overdue by 3 day(s) while: Hospital to upload: preauth form, id proof"
    assert client.get("/hospital/claims/1", headers=hosp).json()["tracker"]["delay_reason"] == want
    assert client.get("/patient/me/claims/1", headers=patient_headers(client, "vikram")).json()["tracker"]["delay_reason"] == want
