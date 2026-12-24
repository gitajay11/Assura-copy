"""Hospital login + scoping, new-claim form validation, and patient lookup (offline, from the LLM cache)."""
import time

import pytest

from app import auth
from helpers import HOSP, INS, files_of, hospital_headers, insurer_headers, raise_claim

LOTUS, SUNRISE = HOSP["lotus"], HOSP["sunrise"]


def login(client, key):
    return hospital_headers(client, key)


# ------------------------------------------------------------------ hospital authentication
def test_login_returns_token_for_the_right_hospital(client):
    r = client.post("/hospital/login", json={"login_id": "ASSURA@LotusCare.com", "password": "Lotus#2026"})   # case-insensitive id
    assert r.status_code == 200 and r.json()["hospital"] == LOTUS[2]
    assert client.get("/hospital/me", headers={"Authorization": f"Bearer {r.json()['token']}"}).json()["hospital"] == LOTUS[2]


@pytest.mark.parametrize("body", [{"login_id": "assura@lotuscare.com", "password": "wrong"},
                                  {"login_id": "nobody@x.com", "password": "Lotus#2026"},
                                  {"login_id": "assura@lotuscare.com", "password": ""},
                                  {"login_id": "assura@lotuscare.com", "password": "Sunrise#2026"},
                                  {"login_id": "assura@arogyashield.com", "password": "ArogyaShield#2026"}])  # insurer id, hospital login
def test_bad_credentials_are_rejected_with_one_message(client, body):
    r = client.post("/hospital/login", json=body)
    assert r.status_code == 401 and r.json()["detail"] == "Invalid login id or password"


def test_every_hospital_has_a_unique_login_and_password():
    us = auth.users("hospital")
    assert len(us) == 4 and len({u["hospital"] for u in us.values()}) == 4
    assert len({u["password_hash"] for u in us.values()}) == 4
    assert all(u["password_hash"].startswith("pbkdf2$") and "#2026" not in u["password_hash"] for u in us.values())
    assert all(i.startswith("assura@") and i.endswith(".com") for i in us)


def test_hospital_routes_need_a_valid_token(client):
    for method, url in [("get", "/hospital/claims"), ("get", "/hospital/claims/1"), ("get", "/hospital/me"),
                        ("get", "/hospital/samples")]:
        assert getattr(client, method)(url).status_code == 401
    assert client.get("/hospital/claims", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.get("/hospital/claims", headers={"Authorization": "Basic abc"}).status_code == 401
    tok = auth.make_token(LOTUS[2], LOTUS[0])
    tampered = tok[:-3] + ("AAA" if not tok.endswith("AAA") else "BBB")
    assert client.get("/hospital/claims", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401


def test_expired_token_is_rejected(client):
    old = auth.make_token(LOTUS[2], LOTUS[0], now=time.time() - 9 * 3600)
    assert auth.read_token(old) is None
    assert client.get("/hospital/claims", headers={"Authorization": f"Bearer {old}"}).status_code == 401


def test_token_cannot_be_swapped_to_another_hospital(client):
    tok = auth.make_token(LOTUS[2], LOTUS[0])
    body, sig = tok.split(".")
    forged_body = auth._b64(('{"role": "hospital", "sub": "%s", "u": "x", "exp": 9999999999}' % SUNRISE[2]).encode())
    assert client.get("/hospital/claims", headers={"Authorization": f"Bearer {forged_body}.{sig}"}).status_code == 401


def test_an_insurer_token_does_not_open_hospital_routes(client):
    ins = insurer_headers(client, "arogya")
    assert client.get("/hospital/claims", headers=ins).status_code == 401
    assert client.get("/hospital/me", headers=ins).status_code == 401


# ------------------------------------------------------------------ hospital scoping
def test_hospital_sees_only_its_own_claims(client):
    a, b = login(client, "lotus"), login(client, "sunrise")
    raise_claim(client, a, "p07")
    raise_claim(client, b, "p01")
    assert [c["patient"] for c in client.get("/hospital/claims", headers=a).json()] == ["Rohan Mehta"]
    assert [c["patient"] for c in client.get("/hospital/claims", headers=b).json()] == ["Anita Deshmukh"]
    assert client.get("/hospital/claims/1", headers=b).status_code == 403
    assert client.get("/hospital/claims/1", headers=a).status_code == 200
    assert client.post("/hospital/claims/1/documents", headers=b, files=files_of("p07")[:1]).status_code == 403


def test_hospital_view_has_dashboard_fields_and_hides_ai_internals(client):
    a, ins = login(client, "lotus"), insurer_headers(client, "arogya")
    d = raise_claim(client, a, "p07").json()
    for hidden in ("recommendation", "risk_score", "confidence", "rule_results", "flags", "evaluation", "audit"):
        assert hidden not in d
    assert d["billed"] == 102630 and d["admission_date"] == "2026-10-12" and d["procedure"] and d["submitted_at"]
    assert d["breakdown"] is None and d["state"] == "REVIEWER_QUEUE"
    client.post("/claims/1/decision", headers=ins, json={"action": "approve", "reviewer": "r", "confirm_high_risk": True})
    assert client.get("/hospital/claims/1", headers=a).json()["breakdown"]["payable"] == 65067


def test_hospital_missing_doc_flow_and_query_response(client):
    a, ins = login(client, "lotus"), insurer_headers(client, "arogya")
    d = raise_claim(client, a, "p07", skip=("discharge_summary",)).json()
    assert d["action_required"] and "discharge summary" in d["pending_action"] and d["messages"]
    summary = [f for f in files_of("p07") if f[1][0].startswith("discharge")]
    d = client.post("/hospital/claims/1/documents", headers=a, files=summary).json()
    assert d["state"] == "REVIEWER_QUEUE" and not d["action_required"]
    client.post("/claims/1/decision", headers=ins, json={"action": "query", "reviewer": "r", "query_text": "Why room 8000?",
                                                         "reason": "need room justification"})
    d = client.get("/hospital/claims/1", headers=a).json()
    assert d["action_required"] and d["query_text"] == "Why room 8000?"


def test_hospital_samples_are_scoped_and_documents_need_ownership(client):
    a, b = login(client, "lotus"), login(client, "sunrise")
    mine = client.get("/hospital/samples", headers=a).json()
    assert mine and all(m["hospital"] == LOTUS[2] for m in mine)
    assert client.post("/hospital/samples/p01/submit", headers=a).status_code == 403   # p01 is a Sunrise sample
    d = client.post("/hospital/samples/p07/submit", headers=a).json()
    doc = client.get(f"/hospital/claims/{d['id']}", headers=a).json()["documents"][0]
    assert client.get(f"/hospital/documents/{d['id']}/{doc['id']}", headers=a).status_code == 200
    assert client.get(f"/hospital/documents/{d['id']}/{doc['id']}", headers=b).status_code == 403


# ------------------------------------------------------------------ insurance providers + new-claim form
def test_two_providers_are_listed_and_every_policy_belongs_to_one(client):
    ps = client.get("/providers").json()
    assert [p["id"] for p in ps] == ["arogya", "jeevan"] and all(p["name"] for p in ps)
    from app.engine.refdata import load
    assert {p["provider"] for p in load().policies.values()} == {"arogya", "jeevan"}


def test_policy_check_validates_provider_and_number(client):
    a = login(client, "lotus")
    ok = client.post("/hospital/policy-check", headers=a, json={"provider": "arogya", "policy_no": " asr-hlt-22-0107 "})
    assert ok.status_code == 200 and ok.json()["holder_name"] == "Rohan Mehta" and ok.json()["valid_until"]
    assert set(ok.json()) == {"valid", "policy_no", "holder_name", "plan", "valid_until", "provider"}   # no sum insured / PED
    wrong = client.post("/hospital/policy-check", headers=a, json={"provider": "jeevan", "policy_no": "ASR-HLT-22-0107"})
    assert wrong.status_code == 400 and "not issued by Jeevan Care Insurance Co." in wrong.json()["detail"]
    nope = client.post("/hospital/policy-check", headers=a, json={"provider": "arogya", "policy_no": "ASR-HLT-99-9999"})
    assert nope.status_code == 400 and "No policy" in nope.json()["detail"]
    assert client.post("/hospital/policy-check", headers=a, json={"provider": "", "policy_no": "x"}).status_code == 400
    assert client.post("/hospital/policy-check", json={"provider": "arogya", "policy_no": "x"}).status_code == 401


def test_new_claim_requires_a_valid_provider_and_policy(client):
    a = login(client, "lotus")
    assert raise_claim(client, a, "p07", provider="jeevan").status_code == 400          # policy belongs to Arogya
    assert raise_claim(client, a, "p07", policy_no="ASR-HLT-00-0000").status_code == 400
    assert raise_claim(client, a, "p07", provider="nobody").status_code == 400
    assert client.post("/hospital/claims", headers=a, files=files_of("p07")).status_code == 422   # fields are required
    assert client.get("/hospital/claims", headers=a).json() == []                       # nothing was created


def test_claim_records_provider_and_entered_policy(client):
    a, ins = login(client, "lotus"), insurer_headers(client, "arogya")
    d = raise_claim(client, a, "p07", policy_no="asr-hlt-22-0107").json()
    assert d["provider"] == "arogya" and d["provider_name"] == "Arogya Shield Health Insurance"
    assert d["declared_policy_no"] == "ASR-HLT-22-0107" and d["state"] == "REVIEWER_QUEUE"
    c = client.get("/claims/1", headers=ins).json()
    assert c["provider"] == "arogya" and not any(f["kind"] == "MISMATCH" for f in c["flags"])


def test_policy_typed_by_hospital_must_match_the_documents(client):
    a, ins = login(client, "lotus"), insurer_headers(client, "arogya")
    # Anita's policy is valid for Arogya, but the uploaded documents are Rohan's (policy ASR-HLT-22-0107)
    raise_claim(client, a, "p07", policy_no="ASR-HLT-24-0101")
    c = client.get("/claims/1", headers=ins).json()
    mism = [f for f in c["flags"] if f["kind"] == "MISMATCH" and "entered by the hospital" in f["message"]]
    assert len(mism) == 1 and "ASR-HLT-24-0101" in mism[0]["evidence"] and "ASR-HLT-22-0107" in mism[0]["evidence"]
    assert c["recommendation"] == "QUERY"


# ------------------------------------------------------------------ patient
def test_patient_lookup_needs_matching_policy_and_dob(client):
    raise_claim(client, login(client, "lotus"), "p07")
    ok = client.post("/patient/lookup", json={"policy_no": "asr-hlt-22-0107", "dob": "1990-03-08"})
    assert ok.status_code == 200 and ok.json()[0]["id"] == 1
    assert client.post("/patient/lookup", json={"policy_no": "ASR-HLT-22-0107", "dob": "1990-03-09"}).status_code == 404
    assert client.post("/patient/lookup", json={"policy_no": "NOPE", "dob": "1990-03-08"}).status_code == 404


def lookup_headers(client, policy_no, dob):
    found = client.post("/patient/lookup", json={"policy_no": policy_no, "dob": dob}).json()
    return {"Authorization": f"Bearer {found[0]['access']}"}


def test_patient_view_is_minimal(client):
    ins = insurer_headers(client, "arogya")
    raise_claim(client, login(client, "lotus"), "p07")
    d = client.get("/patient/claims/1", headers=ins).json()
    assert set(d) == {"id", "patient", "hospital", "state", "owner", "pending_action", "tracker", "breakdown"}
    assert d["breakdown"] is None
    client.post("/claims/1/decision", headers=ins, json={"action": "approve", "reviewer": "r", "confirm_high_risk": True})
    assert client.get("/patient/claims/1", headers=ins).json()["breakdown"]["patient_owes"] == 37563
    assert client.get("/patient/claims/99", headers=ins).status_code == 404


def test_claim_status_needs_proof_of_entitlement(client):
    """Claim ids are sequential: without a sign-in or a successful lookup nobody may read one."""
    raise_claim(client, login(client, "lotus"), "p07")
    for url in ("/patient/claims/1", "/claims/1/patient-message"):
        assert client.get(url).status_code == 401
        assert client.get(url, headers={"Authorization": "Bearer made.up"}).status_code == 401
        assert client.get(url, headers=insurer_headers(client, "arogya")).status_code == 200
        assert client.get(url, headers=login(client, "lotus")).status_code == 200
        assert client.get(url, headers=login(client, "sunrise")).status_code == 404     # another hospital
    from app import auth
    stranger = {"Authorization": f"Bearer {auth.make_token('ASR-HLT-00-0000', 'lookup', 'track')}"}
    assert client.get("/patient/claims/1", headers=stranger).status_code == 404         # another member's lookup token
    owner = client.get("/patient/claims/1", headers=insurer_headers(client, "arogya")).json()
    assert owner["id"] == 1
    from app.engine.refdata import load
    from sqlmodel import Session
    from app import claims, models
    with Session(models.engine) as s:
        no = claims.owner_policy(s.get(models.ClaimRow, 1))
    mine = lookup_headers(client, no, load().policies[no]["dob"])
    assert client.get("/patient/claims/1", headers=mine).status_code == 200


# ------------------------------------------------------------------ rejection reasons reach the hospital too
def test_hospital_sees_why_a_claim_was_rejected(client):
    sun, aro = login(client, "sunrise"), insurer_headers(client, "arogya")
    raise_claim(client, sun, "p05")                                   # cataract inside the 24-month waiting period
    raise_claim(client, sun, "p01")
    note = "Cataract surgery is covered only after 24 months. Please resubmit after 1 June 2027."
    client.post("/claims/1/decision", headers=aro, json={"action": "reject", "reviewer": "r", "patient_note": note,
                                                         "reason": "INTERNAL: reviewer scratch note"})
    d = client.get("/hospital/claims/1", headers=sun).json()
    rej = d["rejection"]
    assert d["state"] == "REJECTED" and rej["reviewer_note"] == note
    assert [r["title"] for r in rej["reasons"]] == ["Waiting period for this treatment"]
    assert rej["reasons"][0]["clause_id"] == "3.3" and "24 months" in rej["reasons"][0]["clause_text"]
    assert d["rejection_headline"] == "Waiting period for this treatment"
    assert "INTERNAL" not in str(d) and "risk" not in str(d).lower()                  # internal reason / scores stay hidden
    listed = {c["id"]: c for c in client.get("/hospital/claims", headers=sun).json()}
    assert listed[1]["rejection_headline"] == "Waiting period for this treatment"     # also on the dashboard row
    assert listed[2]["rejection"] is None and listed[2]["rejection_headline"] is None  # not rejected: nothing shown


def test_a_hospital_cannot_read_another_hospitals_rejection(client):
    sun, lot, aro = login(client, "sunrise"), login(client, "lotus"), insurer_headers(client, "arogya")
    raise_claim(client, sun, "p05")
    client.post("/claims/1/decision", headers=aro, json={"action": "reject", "reviewer": "r"})
    assert client.get("/hospital/claims/1", headers=lot).status_code == 403
    assert client.get("/hospital/claims", headers=lot).json() == []
    assert client.get("/hospital/claims/1", headers=sun).json()["rejection"]["reviewer_note"] == ""   # reasons still shown


def _patient_headers(client, identifier="8825866402", password="0987654321"):
    r = client.post("/patient/login", json={"identifier": identifier, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_patient_policy_detail_shows_the_plan_terms(client):
    h = _patient_headers(client)
    silver = client.get("/patient/me/policies/ASR-HLT-26-0141", headers=h).json()
    plat = client.get("/patient/me/policies/ASR-HLT-26-0140", headers=h).json()
    by = lambda d: {b["label"]: b["value"] for b in d["benefits"] + d["waiting_periods"]}
    assert by(silver)["Room rent"] == "Up to Rs. 3,000 per day" and by(plat)["Room rent"] == "Up to Rs. 15,000 per day"
    assert by(silver)["Sum insured"] == "Rs. 3,00,000" and by(plat)["Sum insured"] == "Rs. 10,00,000"
    assert by(silver)["Pre-existing diseases"] == "48 months" and by(plat)["Pre-existing diseases"] == "24 months"
    assert by(plat)["Co-payment"] == "None"
    clause = lambda d, cid: next(c["text"] for c in d["clauses"] if c["clause_id"] == cid)
    assert "48 months" in clause(silver, "3.2") and "24 months" in clause(plat, "3.2")   # plan-specific wording
    assert silver["holder_name"] == "Sakthi Barathan" and silver["network"]


def test_patient_cannot_open_a_policy_that_is_not_theirs(client):
    h = _patient_headers(client)
    assert client.get("/patient/me/policies/ASR-HLT-24-0101", headers=h).status_code == 403
    assert client.get("/patient/me/policies/ASR-HLT-26-0140").status_code in (401, 403)


# ------------------------------------------------------------------ sum insured across claims, and refused uploads
def test_cover_used_by_approved_claims_is_not_paid_twice(client):
    from sqlmodel import Session
    from app import claims, models
    raise_claim(client, login(client, "lotus"), "p07")
    with Session(models.engine) as s:
        row = s.get(models.ClaimRow, 1)
        no = claims.owner_policy(row)
        assert claims.approved_elsewhere(s, no, claim_id=999) == 0          # not decided yet
    ins = insurer_headers(client, "arogya")
    client.post("/claims/1/decision", headers=ins, json={"action": "approve", "reviewer": "r", "confirm_high_risk": True})
    with Session(models.engine) as s:
        assert claims.approved_elsewhere(s, no, claim_id=999) > 0
        assert claims.approved_elsewhere(s, no, claim_id=1) == 0            # a claim never counts against itself


def test_approval_is_lowered_when_another_claim_used_the_cover(client, monkeypatch):
    from app import claims
    raise_claim(client, login(client, "lotus"), "p07")
    ins = insurer_headers(client, "arogya")
    body = {"action": "approve", "reviewer": "r", "confirm_high_risk": True}
    monkeypatch.setattr(claims, "approved_elsewhere", lambda *a: 10_000_000)
    r = client.post("/claims/1/decision", headers=ins, json=body)
    assert r.status_code == 400 and "approve again" in r.json()["detail"]
    d = client.get("/claims/1", headers=ins).json()
    bd = d["evaluation"]["decision"]["breakdown"]
    assert d["state"] == "REVIEWER_QUEUE" and bd["payable"] == 0 and bd["patient_owes"] == bd["claimed"]
    assert client.post("/claims/1/decision", headers=ins, json=body).status_code == 200


def test_refused_upload_leaves_no_claim(client):
    sun = login(client, "sunrise")
    data = {"provider": "arogya", "policy_no": "ASR-HLT-24-0101"}
    for files in ([("files", ("x.txt", b"hi"))], [("files", ("big.pdf", b"0" * (10 * 1024 * 1024 + 1)))]):
        assert client.post("/hospital/claims", headers=sun, data=data, files=files).status_code == 400
    assert client.get("/hospital/claims", headers=sun).json() == []


def test_no_endpoint_blocks_the_event_loop():
    """Handlers call the AI and the database synchronously, so none may be `async def` (that would stall every request)."""
    import inspect
    from fastapi.routing import APIRoute
    from app.api import router
    assert [r.path for r in router.routes if isinstance(r, APIRoute) and inspect.iscoroutinefunction(r.endpoint)] == []
