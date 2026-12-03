"""Demo patient AJAYKUMAR A: one policy per plan and insurer, and a clean and a flawed upload set for each plan
(sample_uploads/a01..a06, made by scripts/generate_ajay_sets.py). They read offline from the primed LLM cache."""
from pathlib import Path

import pytest

from tests.helpers import hospital_headers, insurer_headers

UPLOADS = Path(__file__).resolve().parents[2] / "sample_uploads"
CLEAN = [("a01_ajay_gold_clean", "sunrise", "arogya", "ASR-HLT-26-0150"),
         ("a03_ajay_silver_clean", "sunrise", "jeevan", "ASR-HLT-26-0153"),
         ("a05_ajay_platinum_clean", "sunrise", "arogya", "ASR-HLT-26-0154")]
FLAWED = [("a02_ajay_gold_flawed", "medplus", "jeevan", "ASR-HLT-26-0151"),
          ("a04_ajay_silver_flawed", "medplus", "arogya", "ASR-HLT-26-0152"),
          ("a06_ajay_platinum_flawed", "medplus", "jeevan", "ASR-HLT-26-0155")]


def raise_set(client, folder, hospital, provider, policy):
    files = [("files", (p.name, p.read_bytes())) for p in sorted((UPLOADS / folder).iterdir())]
    r = client.post("/hospital/claims", headers=hospital_headers(client, hospital),
                    data={"provider": provider, "policy_no": policy, "claim_type": "discharge"}, files=files)
    assert r.status_code == 201, r.text
    return client.get(f"/claims/{r.json()['id']}", headers=insurer_headers(client, provider)).json()


def test_the_patient_signs_in_by_email_or_mobile_and_holds_every_plan(client):
    for ident in ("ajaystark01@gmail.com", "9000000150"):
        r = client.post("/patient/login", json={"identifier": ident, "password": "0987654321"})
        assert r.status_code == 200 and r.json()["name"] == "AJAYKUMAR A"
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    held = {(p["plan"], p["provider_short"]) for p in client.get("/patient/me", headers=h).json()["policies"]}
    assert held == {(plan, prov) for plan in ("Assura Shield Gold", "Assura Shield Silver", "Assura Shield Platinum")
                    for prov in ("Arogya Shield", "Jeevan Care")}
    assert client.post("/patient/login", json={"identifier": "ajaystark01@gmail.com", "password": "wrong"}).status_code == 401


@pytest.mark.parametrize("case", CLEAN, ids=[c[0] for c in CLEAN])
def test_clean_sets_are_approved_without_flags(client, case):
    d = raise_set(client, *case)
    dec = d["evaluation"]["decision"]
    assert d["state"] == "REVIEWER_QUEUE" and d["evaluation"]["missing_docs"] == []
    assert dec["recommendation"] == "APPROVE" and d["flags"] == [] and not d["high_risk"]
    assert [r["rule_id"] for r in d["evaluation"]["rule_results"] if r["status"] != "PASS"] == []


@pytest.mark.parametrize("case", FLAWED, ids=[c[0] for c in FLAWED])
def test_flawed_sets_break_the_room_cap_and_double_bill(client, case):
    d = raise_set(client, *case)
    dec = d["evaluation"]["decision"]
    assert dec["recommendation"] == "PARTIAL" and dec["needs_reviewer"] and d["high_risk"]
    assert {"DUPLICATE"} <= {f["kind"] for f in d["flags"]}
    assert {r["rule_id"] for r in d["evaluation"]["rule_results"] if r["status"] == "FAIL"} == {"R06_ROOM_RENT", "R07_PROPORTIONATE"}
    assert dec["breakdown"]["payable"] < dec["breakdown"]["claimed"]
