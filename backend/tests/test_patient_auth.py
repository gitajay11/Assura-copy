"""Patient portal: email/mobile + password login with validation, and a dashboard scoped to the patient's policies."""
import pytest

from app import auth
from app.engine.refdata import load
from helpers import PATIENT, hospital_headers, insurer_headers, patient_headers, raise_claim


# ------------------------------------------------------------------ identifier validation
@pytest.mark.parametrize("identifier,message", [
    ("", "Enter your email address or mobile number"),
    ("   ", "Enter your email address or mobile number"),
    ("anita.deshmukh@", "valid email"),
    ("@example.com", "valid email"),
    ("anita@example", "valid email"),
    ("two words@example.com", "valid email"),
    ("12345", "10-digit mobile"),
    ("5000000101", "starts with 6, 7, 8 or 9"),
    ("90000001011", "10-digit mobile"),
    ("abcdefghij", "valid email address or a 10-digit"),
    ("90000-0010x", "valid email address or a 10-digit"),
])
def test_malformed_identifier_is_rejected_with_a_helpful_message(client, identifier, message):
    r = client.post("/patient/login", json={"identifier": identifier, "password": "Anita#2026"})
    assert r.status_code == 400 and message in r.json()["detail"]


def test_password_is_validated(client):
    ok_id = PATIENT["anita"][0]
    assert client.post("/patient/login", json={"identifier": ok_id, "password": ""}).json()["detail"] == "Enter your password"
    assert client.post("/patient/login", json={"identifier": ok_id, "password": "x" * 129}).status_code == 400
    assert client.post("/patient/login", json={"password": "x"}).status_code == 422          # field missing


@pytest.mark.parametrize("identifier", ["anita.deshmukh@example.com", "ANITA.Deshmukh@Example.com", "  anita.deshmukh@example.com ",
                                        "9000000101", "+91 90000 00101", "+919000000101", "09000000101", "90000-00101"])
def test_email_or_mobile_in_any_common_format_signs_the_same_patient_in(client, identifier):
    r = client.post("/patient/login", json={"identifier": identifier, "password": "Anita#2026"})
    assert r.status_code == 200 and r.json()["name"] == "Anita Deshmukh"


@pytest.mark.parametrize("body", [{"identifier": "anita.deshmukh@example.com", "password": "wrong"},
                                  {"identifier": "9000000101", "password": "Suresh#2026"},
                                  {"identifier": "nobody@example.com", "password": "Anita#2026"},
                                  {"identifier": "9999999999", "password": "Anita#2026"}])
def test_wrong_credentials_get_one_message_that_does_not_reveal_which_part(client, body):
    r = client.post("/patient/login", json=body)
    assert r.status_code == 401 and r.json()["detail"] == "Incorrect email / mobile number or password"


def test_normalize_identifier():
    assert auth.normalize_identifier(" +91-90000 00101 ") == "9000000101"
    assert auth.normalize_identifier("A@B.com") == "a@b.com"
    with pytest.raises(auth.IdentifierError):
        auth.normalize_identifier("1234567890")


def test_patient_accounts_are_unique_hashed_and_span_both_insurers():
    us = [u for u in {id(u): u for u in auth.users("patient").values()}.values()]
    assert len(us) >= 5 and len({u["password_hash"] for u in us}) == len(us)
    assert all(u["password_hash"].startswith("pbkdf2$") and "#2026" not in u["password_hash"] for u in us)
    pols = load().policies
    assert {pols[p]["provider"] for u in us for p in u["policies"]} == {"arogya", "jeevan"}
    assert all(pols[p]["holder_name"] == u["name"] for u in us for p in u["policies"])
    assert len({u["mobile"] for u in us}) == len(us)


# ------------------------------------------------------------------ roles
def test_tokens_do_not_cross_portals(client):
    pat, hosp, ins = patient_headers(client), hospital_headers(client, "lotus"), insurer_headers(client, "arogya")
    assert client.get("/hospital/claims", headers=pat).status_code == 401
    assert client.get("/claims", headers=pat).status_code == 401
    assert client.get("/insurer/me", headers=pat).status_code == 401
    for other in (hosp, ins):
        assert client.get("/patient/me", headers=other).status_code == 401
        assert client.get("/patient/me/claims", headers=other).status_code == 401
    assert client.get("/patient/me").status_code == 401 and client.get("/patient/me/claims/1").status_code == 401


def test_patient_credentials_do_not_open_other_logins(client):
    assert client.post("/hospital/login", json={"login_id": "anita.deshmukh@example.com", "password": "Anita#2026"}).status_code == 401
    assert client.post("/insurer/login", json={"login_id": "anita.deshmukh@example.com", "password": "Anita#2026"}).status_code == 401


# ------------------------------------------------------------------ dashboard data
NOTE_INTERNAL = "INTERNAL ONLY: reviewer worked it out by hand"
NOTE_FOR_PATIENT = "Your surgery was 16 months after your policy began; you can claim again after 1 June 2027."


def seed_five(client):
    """The five demo patients' claims, in each of their statuses (mirrors scripts/seed_demo.py)."""
    sun, med = hospital_headers(client, "sunrise"), hospital_headers(client, "medplus")
    aro, jee = insurer_headers(client, "arogya"), insurer_headers(client, "jeevan")
    raise_claim(client, sun, "p01")                                                       # Anita: in review
    raise_claim(client, sun, "p14")                                                       # Anita: duplicate, in review
    raise_claim(client, hospital_headers(client, "lotus"), "p02")                        # Suresh
    client.post("/claims/3/decision", headers=jee, json={"action": "approve", "reviewer": "r", "confirm_high_risk": True})
    client.post("/claims/3/settle", headers=jee)                                          # ... settled = completed
    raise_claim(client, sun, "p05")                                                       # Kavita
    client.post("/claims/4/decision", headers=aro, json={"action": "reject", "reviewer": "r", "reason": NOTE_INTERNAL,
                                                         "patient_note": NOTE_FOR_PATIENT})                 # ... rejected
    raise_claim(client, sun, "p04")                                                       # Vikram: waiting on hospital
    raise_claim(client, med, "p11")                                                       # Manoj
    client.post("/claims/6/decision", headers=aro, json={"action": "approve", "reviewer": "r", "confirm_high_risk": True})  # ... approved, unsettled


def test_each_demo_patient_sees_a_different_claim_status(client):
    seed_five(client)
    buckets = {k: [(c["bucket"], c["state"], c["provider"]) for c in
                   client.get("/patient/me/claims", headers=patient_headers(client, k)).json()] for k in PATIENT}
    assert buckets["anita"] == [("active", "REVIEWER_QUEUE", "arogya")] * 2
    assert buckets["suresh"] == [("completed", "SETTLEMENT", "jeevan")]
    assert buckets["kavita"] == [("rejected", "REJECTED", "arogya")]
    assert buckets["vikram"] == [("active", "AWAITING_HOSPITAL", "jeevan")]
    assert buckets["manoj"] == [("active", "APPROVED", "arogya")]
    assert {b[0][0] for b in buckets.values()} == {"active", "completed", "rejected"}


def test_amounts_appear_only_after_the_reviewer_approves(client):
    seed_five(client)
    mine = lambda k: client.get("/patient/me/claims", headers=patient_headers(client, k)).json()
    assert all(c["payable"] is None for c in mine("anita")) and mine("kavita")[0]["payable"] is None
    s, m = mine("suresh")[0], mine("manoj")[0]
    assert s["payable"] == 28629 and s["patient_owes"] == s["billed"] - 28629        # co-pay applied (age 67)
    assert m["payable"] == 102600 and m["patient_owes"] == m["billed"] - 102600


def test_patient_only_sees_their_own_claims_and_policies(client):
    seed_five(client)
    anita = patient_headers(client, "anita", by="mobile")
    assert {c["patient"] if "patient" in c else "x" for c in client.get("/patient/me/claims", headers=anita).json()} == {"x"}
    assert client.get("/patient/me/claims/1", headers=anita).status_code == 200
    assert client.get("/patient/me/claims/3", headers=anita).status_code == 403          # Suresh's claim
    assert client.get("/patient/me/claims/99", headers=anita).status_code == 404
    me = client.get("/patient/me", headers=anita).json()
    assert me["name"] == "Anita Deshmukh" and me["mobile"] == "90******01" and "9000000101" not in str(me)
    # Anita holds two policies, one with each insurer; the seeded test claims are all on the first
    assert [p["policy_no"] for p in me["policies"]] == ["ASR-HLT-24-0101", "ASR-HLT-24-0126"]
    assert [p["claims"] for p in me["policies"]] == [2, 0]
    assert [p["provider_short"] for p in me["policies"]] == ["Arogya Shield", "Jeevan Care"]


def test_policy_validity_and_approved_amount(client):
    seed_five(client)
    from app import claims
    from sqlmodel import Session
    from app import models
    with Session(models.engine) as s:
        p = claims.patient_policies(s, ["ASR-HLT-23-0111"], today="2026-11-28")[0]
        assert p["status"] == "Active" and p["approved_so_far"] == 102600 and p["remaining"] == 500000 - 102600
        assert claims.patient_policies(s, ["ASR-HLT-23-0111"], today="2027-04-01")[0]["status"] == "Expired"
        assert claims.patient_policies(s, ["ASR-HLT-99-9999"]) == []


def test_patient_claim_view_is_the_status_card_plus_tracker(client):
    seed_five(client)
    d = client.get("/patient/me/claims/5", headers=patient_headers(client, "vikram")).json()
    assert d["state"] == "AWAITING_HOSPITAL" and d["owner"] == "Hospital" and d["tracker"]["stages"]
    assert "Hospital to upload" in d["pending_action"]
    for hidden in ("recommendation", "risk_score", "rule_results", "flags", "audit", "evaluation"):
        assert hidden not in d


# ------------------------------------------------------------------ documents and rejection reasons in the patient portal
def test_patient_sees_every_document_the_hospital_uploaded(client):
    seed_five(client)
    anita, vikram = patient_headers(client, "anita"), patient_headers(client, "vikram")
    docs = client.get("/patient/me/claims/1", headers=anita).json()["documents"]
    assert {d["name"]: d["type"] for d in docs} == {"bill.pdf": "bill", "discharge_summary.pdf": "discharge_summary",
                                                    "id_proof.pdf": "id_proof", "preauth_form.pdf": "preauth_form"}
    assert all(d["size"] > 0 and d["uploaded_at"] for d in docs)
    # Vikram's hospital only sent two documents, and that is exactly what he sees (the claim is waiting for the rest)
    names = {d["name"] for d in client.get("/patient/me/claims/5", headers=vikram).json()["documents"]}
    assert names == {"bill.pdf", "discharge_summary.pdf"}


def test_patient_can_open_a_document_only_from_their_own_claim(client):
    seed_five(client)
    anita, kavita = patient_headers(client, "anita"), patient_headers(client, "kavita")
    r = client.get("/patient/me/claims/1/files/bill.pdf", headers=anita)
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and "pdf" in r.headers["content-type"]
    assert client.get("/patient/me/claims/1/files/bill.pdf", headers=kavita).status_code == 403     # someone else's claim
    assert client.get("/patient/me/claims/1/files/bill.pdf").status_code == 401                     # no sign-in
    assert client.get("/patient/me/claims/1/files/nothing.pdf", headers=anita).status_code == 404
    for evil in ("..%2F..%2Fapp%2Fconfig.py", "..%5C..%5Cassura.db", "%2Fetc%2Fpasswd", "bill.pdf%00.png"):
        assert client.get(f"/patient/me/claims/1/files/{evil}", headers=anita).status_code in (404, 422)
    other_role = hospital_headers(client, "sunrise")
    assert client.get("/patient/me/claims/1/files/bill.pdf", headers=other_role).status_code == 401


def test_rejected_claim_explains_why_with_the_policy_clause_and_the_reviewers_note(client):
    seed_five(client)
    d = client.get("/patient/me/claims/4", headers=patient_headers(client, "kavita")).json()
    rej = d["rejection"]
    assert d["state"] == "REJECTED" and rej["reviewer_note"] == NOTE_FOR_PATIENT
    assert [r["title"] for r in rej["reasons"]] == ["Waiting period for this treatment"]
    r = rej["reasons"][0]
    assert r["clause_id"] == "3.3" and "24" in r["clause_text"] and "months" in r["detail"]
    assert NOTE_INTERNAL not in str(d) and "risk" not in str(d).lower() and "confidence" not in str(d)   # nothing internal leaks
    card = client.get("/patient/me/claims", headers=patient_headers(client, "kavita")).json()[0]
    assert card["bucket"] == "rejected" and card["rejection_headline"] == "Waiting period for this treatment"


def test_only_rejected_claims_carry_a_rejection_summary(client):
    seed_five(client)
    for key, cid in (("anita", 1), ("suresh", 3), ("vikram", 5), ("manoj", 6)):
        d = client.get(f"/patient/me/claims/{cid}", headers=patient_headers(client, key)).json()
        assert d["rejection"] is None, key
    assert all(c["rejection_headline"] is None for c in client.get("/patient/me/claims", headers=patient_headers(client, "anita")).json())


def test_rejection_without_a_note_still_gets_the_rule_based_reasons(client):
    sun, aro = hospital_headers(client, "sunrise"), insurer_headers(client, "arogya")
    raise_claim(client, sun, "p05")
    client.post("/claims/1/decision", headers=aro, json={"action": "reject", "reviewer": "r"})
    rej = client.get("/patient/me/claims/1", headers=patient_headers(client, "kavita")).json()["rejection"]
    assert rej["reviewer_note"] == "" and rej["reasons"][0]["clause_id"] == "3.3"


def test_a_duplicate_claim_rejection_says_so(client):
    sun, aro = hospital_headers(client, "sunrise"), insurer_headers(client, "arogya")
    raise_claim(client, sun, "p01")
    raise_claim(client, sun, "p14")                                   # same admission again
    client.post("/claims/2/decision", headers=aro, json={"action": "reject", "reviewer": "r"})
    rej = client.get("/patient/me/claims/2", headers=patient_headers(client, "anita")).json()["rejection"]
    assert [r["title"] for r in rej["reasons"]] == ["Duplicate claim"] and rej["reasons"][0]["clause_id"] == "8.2"


def test_reviewer_note_for_the_patient_is_rejection_only_optional_and_limited(client):
    sun, aro = hospital_headers(client, "sunrise"), insurer_headers(client, "arogya")
    raise_claim(client, sun, "p01")
    long_note = client.post("/claims/1/decision", headers=aro, json={"action": "reject", "reviewer": "r", "reason": "x",
                                                                     "patient_note": "n" * 1001})
    assert long_note.status_code == 400 and "too long" in long_note.json()["detail"]
    ok = client.post("/claims/1/decision", headers=aro, json={"action": "approve", "reviewer": "r",
                                                              "patient_note": "ignored on approval"}).json()
    assert "patient_note" not in ok["evaluation"]["final"]                                  # only used when rejecting
    raise_claim(client, sun, "p05")
    r = client.post("/claims/2/decision", headers=aro, json={"action": "reject", "reviewer": "r",
                                                             "patient_note": "  Please contact the hospital.  "}).json()
    assert r["evaluation"]["final"]["patient_note"] == "Please contact the hospital."        # trimmed
    assert any(a["action"] == "note_for_patient" and a["after"] == "Please contact the hospital." for a in r["audit"])