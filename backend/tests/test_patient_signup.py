"""Patient sign-up: accounts are stored in the database, validated, unique, and can sign in by email or mobile."""
import pytest

GOOD = dict(first_name="Ravi", last_name="Kumar", mobile="9876543210", email="Ravi.Kumar@Example.com",
            password="Strong#2026", confirm_password="Strong#2026")


def signup(client, **kw):
    return client.post("/patient/signup", json={**GOOD, **kw})


def test_signup_creates_account_and_returns_a_working_token(client):
    r = signup(client)
    assert r.status_code == 201 and r.json()["name"] == "Ravi Kumar" and r.json()["login_id"] == "ravi.kumar@example.com"
    me = client.get("/patient/me", headers={"Authorization": "Bearer " + r.json()["token"]})
    assert me.status_code == 200 and me.json()["policies"] == []          # a new patient owns no policies yet


@pytest.mark.parametrize("identifier", ["ravi.kumar@example.com", "RAVI.KUMAR@example.com", "9876543210", "+91 98765 43210"])
def test_new_patient_can_sign_in_by_email_or_mobile(client, identifier):
    signup(client)
    r = client.post("/patient/login", json={"identifier": identifier, "password": "Strong#2026"})
    assert r.status_code == 200 and r.json()["name"] == "Ravi Kumar"


def test_wrong_password_for_new_account_is_rejected(client):
    signup(client)
    r = client.post("/patient/login", json={"identifier": "9876543210", "password": "nope12345"})
    assert r.status_code == 401


def test_password_is_stored_hashed(client):
    from sqlmodel import Session, select
    from app import models
    signup(client)
    with Session(models.engine) as s:
        a = s.exec(select(models.PatientAccount)).one()
    assert "Strong#2026" not in a.password_hash and a.password_hash == a.password_hash.strip() and len(a.password_hash) > 40


@pytest.mark.parametrize("change,message", [
    (dict(first_name=""), "first name"), (dict(last_name=" "), "last name"), (dict(first_name="R4vi"), "letters"),
    (dict(mobile="12345"), "10-digit"), (dict(mobile="5000000101"), "starts with 6"), (dict(mobile="a@b.com"), "10-digit"),
    (dict(email="ravi"), "valid email"), (dict(email="ravi@x"), "valid email"),
    (dict(password="short1", confirm_password="short1"), "at least 8"), (dict(password="onlyletters", confirm_password="onlyletters"), "letter and a number"),
    (dict(confirm_password="Different#1"), "do not match"),
])
def test_invalid_signup_is_rejected_with_a_clear_message(client, change, message):
    r = signup(client, **change)
    assert r.status_code == 400 and message in r.json()["detail"]


def test_duplicate_email_or_mobile_is_rejected(client):
    assert signup(client).status_code == 201
    assert signup(client, mobile="9123456780").status_code == 409                       # same email
    assert signup(client, email="other@example.com").status_code == 409                 # same mobile


def test_cannot_register_over_a_demo_account(client):
    assert signup(client, email="anita.deshmukh@example.com").status_code == 409
    assert signup(client, mobile="9000000101").status_code == 409
