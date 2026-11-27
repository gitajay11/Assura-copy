"""Anita Deshmukh's second policy (Jeevan Care): one clean claim at Sunrise, one red-flagged claim at Lotus."""
from app.engine.refdata import load
from helpers import hospital_headers, insurer_headers, patient_headers, raise_packet

FLAGS = lambda d: sorted({f["kind"] for f in d["flags"]})


def raise_both(client):
    sun, lot = hospital_headers(client, "sunrise"), hospital_headers(client, "lotus")
    assert raise_packet(client, sun, "p21").status_code == 201
    assert raise_packet(client, lot, "p22").status_code == 201
    return sun, lot


def test_anita_holds_two_policies_one_with_each_insurer(client):
    pols = load().policies
    assert pols["ASR-HLT-24-0101"]["provider"] == "arogya" and pols["ASR-HLT-24-0126"]["provider"] == "jeevan"
    assert pols["ASR-HLT-24-0126"]["holder_name"] == "Anita Deshmukh" and pols["ASR-HLT-24-0126"]["dob"] == "1988-07-14"
    me = client.get("/patient/me", headers=patient_headers(client, "anita")).json()
    assert {p["provider_short"] for p in me["policies"]} == {"Arogya Shield", "Jeevan Care"}
    assert all(p["status"] in ("Active", "Expired") and p["holder_name"] == "Anita Deshmukh" for p in me["policies"])


def test_the_policy_belongs_to_jeevan_care_so_arogya_cannot_be_chosen_for_it(client):
    lot = hospital_headers(client, "lotus")
    r = raise_packet(client, lot, "p22", provider="arogya")
    assert r.status_code == 400 and "not issued by Arogya Shield" in r.json()["detail"]
    ok = client.post("/hospital/policy-check", headers=lot, json={"provider": "jeevan", "policy_no": "asr-hlt-24-0126"})
    assert ok.status_code == 200 and ok.json()["holder_name"] == "Anita Deshmukh"


def test_the_sunrise_claim_is_clean_and_good_to_go(client):
    raise_both(client)
    jee = insurer_headers(client, "jeevan")
    d = client.get("/claims/1", headers=jee).json()
    ev = d["evaluation"]
    assert d["hospital"].startswith("Sunrise") and d["provider"] == "jeevan" and d["state"] == "REVIEWER_QUEUE"
    assert d["recommendation"] == "APPROVE" and d["flags"] == [] and ev["decision"]["needs_reviewer"] is False
    assert d["high_risk"] is False and all(r["status"] == "PASS" for r in d["rule_results"])
    assert {x["type"] for x in d["documents"]} == {"bill", "discharge_summary", "id_proof", "preauth_form",
                                                   "prescription", "lab_report", "policy"}
    ok = client.post("/claims/1/decision", headers=jee, json={"action": "approve", "reviewer": "r"})
    assert ok.status_code == 200 and ok.json()["state"] == "APPROVED"                     # no extra confirmation needed
    assert ok.json()["evaluation"]["final"]["payable"] == 89480


def test_the_lotus_claim_is_red_on_several_counts(client):
    raise_both(client)
    jee = insurer_headers(client, "jeevan")
    d = client.get("/claims/2", headers=jee).json()
    assert d["hospital"].startswith("Lotus") and d["recommendation"] == "QUERY" and d["high_risk"] is True
    assert FLAGS(d) == ["BILLING", "DUPLICATE", "LOS"]
    sev = {(f["kind"], f["severity"]) for f in d["flags"]}
    assert ("LOS", "high") in sev and ("DUPLICATE", "medium") in sev and ("BILLING", "medium") in sev
    assert len([f for f in d["flags"] if f["kind"] == "BILLING"]) == 3               # three inflated drug prices
    assert d["risk_score"] >= 0.8 and d["evaluation"]["decision"]["needs_reviewer"] is True
    refused = client.post("/claims/2/decision", headers=jee, json={"action": "approve", "reviewer": "r", "reason": "override"})
    assert refused.status_code == 400 and "risk score is high" in refused.json()["detail"]   # the second check applies here


def test_each_party_sees_only_its_own_side_of_the_two_claims(client):
    sun, lot = raise_both(client)
    jee, aro = insurer_headers(client, "jeevan"), insurer_headers(client, "arogya")
    assert [c["id"] for c in client.get("/claims", headers=jee).json()] == [2, 1]
    assert client.get("/claims", headers=aro).json() == []                              # Arogya never sees Jeevan's policy
    assert [c["id"] for c in client.get("/hospital/claims", headers=sun).json()] == [1]
    assert [c["id"] for c in client.get("/hospital/claims", headers=lot).json()] == [2]
    assert client.get("/hospital/claims/2", headers=sun).status_code == 403


def test_anita_sees_both_claims_under_her_jeevan_care_policy(client):
    raise_both(client)
    anita = patient_headers(client, "anita")
    claims = client.get("/patient/me/claims", headers=anita).json()
    assert sorted((c["id"], c["provider_short"], c["policy_no"]) for c in claims) == [
        (1, "Jeevan Care", "ASR-HLT-24-0126"), (2, "Jeevan Care", "ASR-HLT-24-0126")]
    assert all(c["bucket"] == "active" for c in claims)
    est = {c["id"]: c["estimate"] for c in claims}
    assert est[1]["payable"] == 89480 and est[1]["patient_owes"] == 1150
    pols = {p["policy_no"]: p for p in client.get("/patient/me", headers=anita).json()["policies"]}
    assert pols["ASR-HLT-24-0126"]["claims"] == 2 and pols["ASR-HLT-24-0101"]["claims"] == 0
