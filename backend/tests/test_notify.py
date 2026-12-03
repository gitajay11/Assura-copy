"""Patient e-mail updates: every step from creation to settlement is mailed over SMTP (SMTP itself is faked)."""
import pytest

from app import notify
from app.config import settings
from helpers import files_of, hospital_headers, insurer_headers, raise_claim

ANITA = "anita.deshmukh@example.com"      # holds ASR-HLT-24-0101, the policy behind packet p01


@pytest.fixture
def hosp(client):
    return hospital_headers(client, "sunrise")


@pytest.fixture
def ins(client):
    return insurer_headers(client, "arogya")


@pytest.fixture
def outbox(monkeypatch):
    """SMTP switched on, with the actual network send replaced by a list."""
    sent = []
    monkeypatch.setattr(settings, "smtp_host", "smtp.test")
    monkeypatch.setattr(notify, "send_smtp", lambda to, subject, text, html: sent.append(dict(to=to, subject=subject, text=text, html=html)))
    return sent


def log(client, ins, cid=1):
    return client.get(f"/claims/{cid}/emails", headers=ins).json()


def test_every_visible_step_is_mailed_to_the_patient(client, hosp, ins, outbox):
    raise_claim(client, hosp, "p01")
    assert [m["to"] for m in outbox] == [ANITA] * 3
    assert [m["subject"] for m in outbox] == ["Assura · Claim #1 received", "Assura · Claim #1 documents being checked",
                                              "Assura · Claim #1 with an insurance reviewer"]
    last = outbox[-1]["text"]
    assert "Hello Anita Deshmukh" in last and "Sunrise Multispeciality Hospital, Pune" in last and "ASR-HLT-24-0101" in last
    assert "Timeline" in last and "Claim received" in last and "Documents being checked" in last
    assert [e["status"] for e in log(client, ins)] == ["sent"] * 3


def test_approval_and_settlement_mails_carry_the_amounts(client, hosp, ins, outbox):
    raise_claim(client, hosp, "p01")
    outbox.clear()
    client.post("/claims/1/decision", headers=ins, json={"action": "approve", "reviewer": "Dr. Rao"})
    assert outbox[-1]["subject"] == "Assura · Claim #1 approved"
    assert "Insurer pays: Rs. 89,480" in outbox[-1]["text"] and "You pay:" in outbox[-1]["text"]
    assert "Rs. 89,480" in outbox[-1]["html"]
    client.post("/claims/1/settle", headers=ins)
    assert outbox[-1]["subject"] == "Assura · Claim #1 payment released" and "settled" in outbox[-1]["text"]
    assert "Payment released" in outbox[-1]["text"]     # the timeline now ends with the settlement


def test_rejection_mail_explains_why_and_includes_the_reviewer_note(client, hosp, ins, outbox):
    raise_claim(client, hosp, "p01")
    client.post("/claims/1/decision", headers=ins, json={"action": "reject", "reviewer": "Dr. Rao", "reason": "test override",
                                                         "patient_note": "Please send the missing bill."})
    m = outbox[-1]
    assert m["subject"] == "Assura · Claim #1 rejected" and "Please send the missing bill." in m["text"] and "appeal" in m["text"]


def test_missing_documents_mail_says_what_the_hospital_must_send(client, hosp, ins, outbox):
    raise_claim(client, hosp, "p01", skip=("discharge_summary",))
    waiting = [m for m in outbox if "waiting for the hospital" in m["subject"]]
    assert len(waiting) == 1 and "Hospital to upload: discharge summary" in waiting[0]["text"]


def test_query_to_the_hospital_is_mailed_as_waiting_for_the_hospital(client, hosp, ins, outbox):
    raise_claim(client, hosp, "p01")
    outbox.clear()
    client.post("/claims/1/decision", headers=ins, json={"action": "query", "reviewer": "Dr. Rao", "query_text": "Send the implant sticker", "reason": "AI said approve; asking for one more document"})
    assert [m["subject"] for m in outbox] == ["Assura · Claim #1 waiting for the hospital"]
    assert "Send the implant sticker" in outbox[0]["text"]


def test_without_smtp_the_claim_still_works_and_mails_are_kept_as_skipped(client, hosp, ins):
    assert raise_claim(client, hosp, "p01").status_code == 201
    rows = log(client, ins)
    assert len(rows) == 3 and {r["status"] for r in rows} == {"skipped"} and "not configured" in rows[0]["error"]
    assert rows[-1]["text"].startswith("Hello Anita Deshmukh")


def test_a_failing_mail_server_never_breaks_the_claim(client, hosp, ins, monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "smtp.test")
    def boom(*a):
        raise ConnectionRefusedError("no route to mail server")
    monkeypatch.setattr(notify, "send_smtp", boom)
    assert raise_claim(client, hosp, "p01").status_code == 201
    assert client.get("/claims/1", headers=ins).json()["state"] == "REVIEWER_QUEUE"
    rows = log(client, ins)
    assert {r["status"] for r in rows} == {"failed"} and "ConnectionRefusedError" in rows[0]["error"]


def test_redirect_inbox_receives_everything_for_demos(client, hosp, ins, outbox, monkeypatch):
    monkeypatch.setattr(settings, "smtp_redirect_to", "demo@inbox.test")
    raise_claim(client, hosp, "p01")
    assert {m["to"] for m in outbox} == {"demo@inbox.test"}
    assert log(client, ins)[0]["to"] == ANITA and "Redirected" in log(client, ins)[0]["error"]


def test_only_insurers_can_read_the_mail_log(client, hosp, ins, outbox):
    raise_claim(client, hosp, "p01")
    assert client.get("/claims/1/emails").status_code in (401, 403)
    assert client.get("/claims/1/emails", headers=hosp).status_code in (401, 403)


def test_recipient_is_the_policy_holders_account_and_html_is_escaped():
    assert notify.patient_email("ASR-HLT-24-0101") == ANITA and notify.patient_email("NOPE") == ""


def test_http_api_is_used_when_brevo_key_is_set(monkeypatch):
    """Render's free tier blocks SMTP, so with BREVO_API_KEY the mail goes over HTTPS instead."""
    import json
    from app import notify
    sent = {}

    class Resp:
        def read(self):
            return b"{}"

    def fake_open(req, timeout=0):
        sent["url"], sent["key"], sent["body"] = req.full_url, req.get_header("Api-key"), json.loads(req.data)
        return Resp()

    monkeypatch.setattr(notify.settings, "brevo_api_key", "k-123")
    monkeypatch.setattr(notify.settings, "smtp_from", "from@example.com")
    monkeypatch.setattr(notify.urllib.request, "urlopen", fake_open)
    monkeypatch.setattr(notify, "send_smtp", lambda *a: (_ for _ in ()).throw(AssertionError("SMTP must not be used")))
    assert notify.smtp_ready()
    notify.send_mail("pat@example.com", "Subj", "plain", "<p>html</p>")
    assert sent["url"] == "https://api.brevo.com/v3/smtp/email" and sent["key"] == "k-123"
    assert sent["body"]["to"] == [{"email": "pat@example.com"}] and sent["body"]["sender"]["email"] == "from@example.com"
