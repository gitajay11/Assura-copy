"""Insurer console login: one account per provider, every console call scoped to that provider."""
import time

import pytest

from app import auth
from helpers import HOSP, INS, hospital_headers, insurer_headers, raise_claim


def test_each_provider_logs_in_and_lands_on_its_own_identity(client):
    for key, (login_id, pw, name) in INS.items():
        r = client.post("/insurer/login", json={"login_id": login_id.upper(), "password": pw})   # case-insensitive id
        assert r.status_code == 200 and r.json()["provider"] == key and r.json()["provider_name"] == name
        me = client.get("/insurer/me", headers={"Authorization": f"Bearer {r.json()['token']}"}).json()
        assert me["provider"] == key and me["login_id"] == login_id


@pytest.mark.parametrize("body", [{"login_id": "assura@arogyashield.com", "password": "wrong"},
                                  {"login_id": "assura@arogyashield.com", "password": ""},
                                  {"login_id": "assura@arogyashield.com", "password": "JeevanCare#2026"},
                                  {"login_id": "nobody@x.com", "password": "ArogyaShield#2026"},
                                  {"login_id": "assura@lotuscare.com", "password": "Lotus#2026"}])   # a hospital login
def test_bad_credentials_get_one_message(client, body):
    r = client.post("/insurer/login", json=body)
    assert r.status_code == 401 and r.json()["detail"] == "Invalid login id or password"


def test_accounts_are_unique_hashed_and_in_the_assura_email_format():
    us = auth.users("insurer")
    assert set(u["provider"] for u in us.values()) == {"arogya", "jeevan"} and len(us) == 2
    assert all(i.startswith("assura@") and i.endswith(".com") for i in us)
    assert len({u["password_hash"] for u in us.values()}) == 2
    assert all(u["password_hash"].startswith("pbkdf2$") and "#2026" not in u["password_hash"] for u in us.values())
    assert not set(us) & set(auth.users("hospital"))        # no id is shared between the two portals


CONSOLE = [("get", "/claims"), ("get", "/claims/1"), ("post", "/claims/1/decision"), ("post", "/claims/1/settle"),
           ("post", "/claims/1/process"), ("get", "/claims/1/audit"), ("get", "/claims/1/tracker"),
           ("get", "/claims/1/documents/1/file"), ("get", "/demo/packets"), ("post", "/demo/packets/p01/submit"),
           ("get", "/insurer/me")]


@pytest.mark.parametrize("method,url", CONSOLE)
def test_every_console_endpoint_needs_an_insurer_token(client, method, url):
    assert getattr(client, method)(url).status_code == 401
    assert getattr(client, method)(url, headers={"Authorization": "Bearer junk"}).status_code == 401
    hosp = hospital_headers(client, "sunrise")                        # a hospital token is the wrong role
    assert getattr(client, method)(url, headers=hosp).status_code == 401


def test_expired_and_forged_insurer_tokens_are_rejected(client):
    old = auth.make_token("arogya", "assura@arogyashield.com", "insurer", now=time.time() - 9 * 3600)
    assert client.get("/claims", headers={"Authorization": f"Bearer {old}"}).status_code == 401
    tok = auth.make_token("arogya", "assura@arogyashield.com", "insurer")
    _, sig = tok.split(".")
    forged = auth._b64(b'{"role": "insurer", "sub": "jeevan", "u": "x", "exp": 9999999999}')
    assert client.get("/claims", headers={"Authorization": f"Bearer {forged}.{sig}"}).status_code == 401


def test_each_provider_sees_and_acts_on_only_its_own_claims(client):
    h = hospital_headers(client, "lotus")
    raise_claim(client, h, "p07")                                     # Arogya policy
    raise_claim(client, h, "p02")                                     # Jeevan policy
    aro, jee = insurer_headers(client, "arogya"), insurer_headers(client, "jeevan")
    assert [c["patient"] for c in client.get("/claims", headers=aro).json()] == ["Rohan Mehta"]
    assert [c["patient"] for c in client.get("/claims", headers=jee).json()] == ["Suresh Iyer"]
    assert client.get("/claims/1", headers=aro).status_code == 200
    for method, url in [("get", "/claims/1"), ("get", "/claims/1/audit"), ("get", "/claims/1/tracker"),
                        ("get", "/claims/1/documents/1/file"), ("post", "/claims/1/process"),
                        ("post", "/claims/1/settle")]:
        assert getattr(client, method)(url, headers=jee).status_code == 403, (method, url)
    r = client.post("/claims/1/decision", headers=jee, json={"action": "approve", "reviewer": "x"})
    assert r.status_code == 403
    assert client.get("/claims/1", headers=aro).json()["state"] == "REVIEWER_QUEUE"      # untouched by the other provider
    assert client.post("/claims/2/decision", headers=jee, json={"action": "approve", "reviewer": "x"}).status_code == 200


def test_demo_packets_follow_the_provider(client):
    aro, jee = insurer_headers(client, "arogya"), insurer_headers(client, "jeevan")
    assert {m["provider"] for m in client.get("/demo/packets", headers=aro).json()} == {"arogya"}
    assert {m["provider"] for m in client.get("/demo/packets", headers=jee).json()} == {"jeevan"}
    assert client.post("/demo/packets/p07/submit", headers=jee).status_code == 403
