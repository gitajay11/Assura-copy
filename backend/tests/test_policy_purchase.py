"""Buying a policy: it is stored in the database, belongs to the buyer, and the rules engine / hospital entry see it."""
from datetime import date

import pytest

from app import purchase
from app.engine import refdata
from helpers import patient_headers

BUY = dict(provider="arogya", plan="Assura Shield Gold", dob="1990-05-20", gender="F", declared_ped=[], accept_terms=True)


def new_patient(client):
    r = client.post("/patient/signup", json=dict(first_name="Meera", last_name="Nair", mobile="9812345670", email="meera@example.com",
                                                 password="Meera#2026", confirm_password="Meera#2026"))
    return {"Authorization": "Bearer " + r.json()["token"]}


def test_plans_come_from_the_rule_pack(client):
    h = new_patient(client)
    r = client.get("/patient/plans?dob=1990-05-20", headers=h).json()
    by = {p["plan"]: p for p in r["plans"]}
    assert set(by) == {"Assura Shield Silver", "Assura Shield Gold", "Assura Shield Platinum"}
    assert "No co-payment" in " ".join(by["Assura Shield Platinum"]["highlights"])
    assert by["Assura Shield Platinum"]["premium"] > by["Assura Shield Silver"]["premium"]
    assert {p["id"] for p in r["providers"]} == {"arogya", "jeevan"}


def test_plans_need_sign_in(client):
    assert client.get("/patient/plans").status_code == 401


def test_buying_a_policy_adds_it_to_the_patient(client):
    h = new_patient(client)
    r = client.post("/patient/me/policies", json=BUY, headers=h)
    assert r.status_code == 201
    no = r.json()["policy_no"]
    me = client.get("/patient/me", headers=h).json()
    assert [p["policy_no"] for p in me["policies"]] == [no]
    assert me["policies"][0]["plan"] == "Assura Shield Gold" and me["policies"][0]["holder_name"] == "Meera Nair"
    assert client.get(f"/patient/me/policies/{no}", headers=h).status_code == 200


def test_policy_is_visible_to_the_rules_engine_and_unknown_numbers_still_miss(client):
    h = new_patient(client)
    no = client.post("/patient/me/policies", json=BUY, headers=h).json()["policy_no"]
    book = refdata.load().policies
    assert book.get(no)["plan"] == "Assura Shield Gold" and book.get(no)["sum_insured"] == 500000
    assert no in book and book.get("ASR-HLT-99-0000") is None and "ASR-HLT-99-0000" not in book


def test_policy_belongs_only_to_its_buyer(client):
    h = new_patient(client)
    no = client.post("/patient/me/policies", json=BUY, headers=h).json()["policy_no"]
    other = patient_headers(client, "anita")
    assert client.get(f"/patient/me/policies/{no}", headers=other).status_code == 403


def test_two_purchases_get_different_numbers(client):
    h = new_patient(client)
    a = client.post("/patient/me/policies", json=BUY, headers=h).json()["policy_no"]
    b = client.post("/patient/me/policies", json={**BUY, "plan": "Assura Shield Silver", "provider": "jeevan"}, headers=h).json()["policy_no"]
    assert a != b


def test_a_demo_patient_can_buy_too_and_keeps_old_policies(client):
    h = patient_headers(client, "anita")
    before = len(client.get("/patient/me", headers=h).json()["policies"])
    assert client.post("/patient/me/policies", json=BUY, headers=h).status_code == 201
    assert len(client.get("/patient/me", headers=h).json()["policies"]) == before + 1


@pytest.mark.parametrize("change,message", [
    (dict(accept_terms=False), "accept the terms"), (dict(provider="x"), "provider"), (dict(plan="Gold Plus"), "plan"),
    (dict(gender="X"), "gender"), (dict(dob=""), "date of birth"), (dict(dob="2999-01-01"), "future"),
    (dict(dob="2015-01-01"), "aged 18 to 65"), (dict(dob="1940-01-01"), "aged 18 to 65"), (dict(declared_ped=["Gout"]), "from the list"),
])
def test_invalid_purchase_is_rejected(client, change, message):
    h = new_patient(client)
    r = client.post("/patient/me/policies", json={**BUY, **change}, headers=h)
    assert r.status_code == 400 and message in r.json()["detail"]


def test_premium_rises_with_age_and_leap_day_purchase_is_valid():
    assert purchase.premium(10000, 30) < purchase.premium(10000, 40) < purchase.premium(10000, 50) < purchase.premium(10000, 60)
    assert purchase.age_on("2000-02-29", date(2026, 2, 28)) == 25


def test_plan_details_before_buying(client):
    h = new_patient(client)
    d = client.get("/patient/plans/details", params={"plan": "Assura Shield Platinum"}, headers=h).json()
    assert d["plan"] == "Assura Shield Platinum"
    assert {b["label"] for b in d["benefits"]} >= {"Sum insured", "Room rent", "Co-payment"}
    assert next(b for b in d["benefits"] if b["label"] == "Sum insured")["value"] == "Rs. 10,00,000"
    assert d["waiting_periods"] and d["exclusions"] and d["clauses"] and d["network"]
    assert "24 months" in next(w for w in d["waiting_periods"] if w["label"] == "Pre-existing diseases")["value"]
    assert client.get("/patient/plans/details", params={"plan": "Nope"}, headers=h).status_code == 404
    assert client.get("/patient/plans/details", params={"plan": "Assura Shield Gold"}).status_code == 401


def test_policy_confirmation_email_is_logged_with_the_policy_details(client, monkeypatch):
    from sqlmodel import Session, select
    from app import models, notify
    from app.config import settings
    sent = []
    monkeypatch.setattr(settings, "brevo_api_key", "test-key")
    monkeypatch.setattr(notify, "send_mail", lambda to, sub, text, html: sent.append((to, sub, text)))
    h = new_patient(client)
    no = client.post("/patient/me/policies", json=BUY, headers=h).json()["policy_no"]
    assert sent and sent[0][0] == "meera@example.com" and no in sent[0][1]
    assert "Assura Shield Gold" in sent[0][2] and "Rs. 5,00,000" in sent[0][2] and "Waiting periods" in sent[0][2]
    with Session(models.engine) as s:
        log = s.exec(select(models.EmailLog).where(models.EmailLog.state == "POLICY_PURCHASED")).one()
    assert log.status == "sent" and log.claim_id == 0


def test_a_failing_mail_server_does_not_fail_the_purchase(client, monkeypatch):
    from app import notify
    from app.config import settings
    monkeypatch.setattr(settings, "brevo_api_key", "test-key")
    def boom(*a): raise RuntimeError("down")
    monkeypatch.setattr(notify, "send_mail", boom)
    h = new_patient(client)
    assert client.post("/patient/me/policies", json=BUY, headers=h).status_code == 201


def test_claim_mail_reaches_a_patient_who_bought_the_policy_in_the_portal(client):
    from app import notify
    h = new_patient(client)
    no = client.post("/patient/me/policies", json=BUY, headers=h).json()["policy_no"]
    assert notify.patient_email(no) == "meera@example.com"
