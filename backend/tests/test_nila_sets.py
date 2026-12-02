"""The two upload sets for the demo patient Nila (sample_uploads/n01..n02, made by scripts/generate_nila_sets.py).
They must read correctly offline (their extraction answers are primed in the LLM cache) and behave as described."""
from pathlib import Path

import pytest

from tests.helpers import hospital_headers, insurer_headers

UPLOADS = Path(__file__).resolve().parents[2] / "sample_uploads"


def raise_set(client, folder, hospital, provider, policy):
    files = [("files", (p.name, p.read_bytes())) for p in sorted((UPLOADS / folder).iterdir())]
    r = client.post("/hospital/claims", headers=hospital_headers(client, hospital),
                    data={"provider": provider, "policy_no": policy, "claim_type": "discharge"}, files=files)
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    return client.get(f"/claims/{cid}", headers=insurer_headers(client, provider)).json()


def test_set_a_is_clean_on_the_gold_plan(client):
    d = raise_set(client, "n01_nila_set_A_clean", "sunrise", "arogya", "ASR-HLT-26-0130")
    dec = d["evaluation"]["decision"]
    assert d["state"] == "REVIEWER_QUEUE" and d["evaluation"]["missing_docs"] == []
    assert dec["recommendation"] == "APPROVE" and not dec["needs_reviewer"] and dec["confidence"] >= 0.95
    assert d["flags"] == [] and not d["high_risk"]
    assert [r["rule_id"] for r in d["evaluation"]["rule_results"] if r["status"] != "PASS"] == []
    assert {x["clause_id"] for x in dec["breakdown"]["disallowed"]} == {"8.1"}        # only the standard non-payables


def test_set_b_breaks_the_silver_room_cap_and_double_bills(client):
    d = raise_set(client, "n02_nila_set_B_flawed", "medplus", "jeevan", "ASR-HLT-26-0131")
    dec = d["evaluation"]["decision"]
    assert dec["recommendation"] == "PARTIAL" and dec["needs_reviewer"] and d["high_risk"]
    assert sorted(f["kind"] for f in d["flags"]) == ["DUPLICATE", "DUPLICATE"]
    failed = {r["rule_id"] for r in d["evaluation"]["rule_results"] if r["status"] == "FAIL"}
    assert failed == {"R06_ROOM_RENT", "R07_PROPORTIONATE"}
    room = next(x for x in dec["breakdown"]["disallowed"] if x["clause_id"] == "5.1")
    assert room["amount"] == 3000                           # Rs.4000/day against the Silver cap of Rs.3000/day, 3 nights
    assert dec["breakdown"]["payable"] < dec["breakdown"]["claimed"] - 20000


def test_the_same_room_rate_would_be_within_the_gold_cap(client):
    """Set B's Rs.4000/day room is only a problem because the policy is Silver."""
    from app.engine.payable import room_cap_per_day
    from app.engine.refdata import load
    ref = load()
    silver, gold = ref.policies["ASR-HLT-26-0131"], ref.policies["ASR-HLT-26-0130"]
    assert room_cap_per_day(None, "Semi-private room", silver["sum_insured"], ref, silver) < 4000 <= \
        room_cap_per_day(None, "Semi-private room", gold["sum_insured"], ref, gold)


def test_approving_a_duplicate_over_a_reject_recommendation_still_records_the_amount_paid(client):
    """Regression: a reviewer approving against a REJECT recommendation left 'payable' empty, so the patient's
    remaining cover never went down after settlement."""
    from sqlmodel import Session

    from app import claims, models
    raise_set(client, "n01_nila_set_A_clean", "sunrise", "arogya", "ASR-HLT-26-0130")
    dup = raise_set(client, "n01_nila_set_A_clean", "sunrise", "arogya", "ASR-HLT-26-0130")
    assert dup["recommendation"] == "REJECT" and dup["evaluation"]["decision"]["breakdown"] is None
    ins = insurer_headers(client, "arogya")
    r = client.post(f"/claims/{dup['id']}/decision", headers=ins, json={
        "action": "approve", "reviewer": "r", "reason": "override", "confirm_high_risk": True})
    assert r.status_code == 200, r.text
    assert r.json()["evaluation"]["final"]["payable"] == 89480
    assert client.post(f"/claims/{dup['id']}/settle", headers=ins).status_code == 200
    with Session(models.engine) as s:
        p = claims.patient_policies(s, ["ASR-HLT-26-0130"])[0]
    assert p["approved_so_far"] == 89480 and p["remaining"] == p["sum_insured"] - 89480
