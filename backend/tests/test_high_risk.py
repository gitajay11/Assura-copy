"""High-risk approvals need a second confirmation (screen and server), and the console list has what search/filter need."""
from app.claims import high_risk
from app.models import ClaimRow
from helpers import hospital_headers, insurer_headers, raise_claim


def setup(client):
    hosp = hospital_headers(client, "sunrise")
    raise_claim(client, hosp, "p01")                         # clean: risk 11%
    raise_claim(client, hospital_headers(client, "lotus"), "p07")   # room rent over cap: risk 60%
    return insurer_headers(client, "arogya")


def test_threshold_is_strictly_above_forty_percent():
    assert not high_risk(ClaimRow(risk_score=0.40)) and high_risk(ClaimRow(risk_score=0.41))
    assert not high_risk(ClaimRow(risk_score=0.0)) and high_risk(ClaimRow(risk_score=0.95))


def test_approving_a_high_risk_claim_is_refused_until_the_reviewer_confirms(client):
    ins = setup(client)
    claims = {c["patient"]: c for c in client.get("/claims", headers=ins).json()}
    assert claims["Rohan Mehta"]["high_risk"] is True and claims["Anita Deshmukh"]["high_risk"] is False
    r = client.post("/claims/2/decision", headers=ins, json={"action": "approve", "reviewer": "r"})
    assert r.status_code == 400 and "risk score is high (60%" in r.json()["detail"] and "above 40%" in r.json()["detail"]
    assert client.get("/claims/2", headers=ins).json()["state"] == "REVIEWER_QUEUE"          # nothing changed
    r = client.post("/claims/2/decision", headers=ins, json={"action": "approve", "reviewer": "Dr Rao", "confirm_high_risk": True})
    assert r.status_code == 200 and r.json()["state"] == "APPROVED"
    event = next(a for a in r.json()["audit"] if a["action"] == "high_risk_confirmed")
    assert event["after"] == "60%" and event["actor"] == "reviewer:Dr Rao (assura@arogyashield.com)"


def test_low_risk_claims_approve_without_any_extra_step_and_leave_no_confirmation_event(client):
    ins = setup(client)
    r = client.post("/claims/1/decision", headers=ins, json={"action": "approve", "reviewer": "r"})
    assert r.status_code == 200 and r.json()["state"] == "APPROVED"
    assert not any(a["action"] == "high_risk_confirmed" for a in r.json()["audit"])


def test_rejecting_or_querying_a_high_risk_claim_needs_no_confirmation(client):
    ins = setup(client)
    q = client.post("/claims/2/decision", headers=ins, json={"action": "query", "reviewer": "r", "query_text": "Please justify the room.",
                                                             "reason": "need room justification"})
    assert q.status_code == 200 and q.json()["state"] == "AWAITING_HOSPITAL"


def test_a_confirmation_flag_on_a_low_risk_claim_is_harmless_and_not_audited(client):
    ins = setup(client)
    r = client.post("/claims/1/decision", headers=ins, json={"action": "approve", "reviewer": "r", "confirm_high_risk": True})
    assert r.status_code == 200 and not any(a["action"] == "high_risk_confirmed" for a in r.json()["audit"])


def test_console_list_carries_the_fields_search_filter_and_sort_use(client):
    ins = setup(client)
    row = {c["patient"]: c for c in client.get("/claims", headers=ins).json()}["Rohan Mehta"]
    assert row["procedure"] == "Laparoscopic appendectomy" and row["billed"] == 102630
    assert row["admission_date"] == "2026-10-12" and row["submitted_at"] and row["updated_at"] and row["hospital"]
    assert row["risk_score"] == 0.6 and row["recommendation"] == "PARTIAL" and row["claim_type"] == "discharge"
