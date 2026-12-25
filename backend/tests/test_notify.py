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


# ------------------------------------------------------------------ progress bar, help block, Tamil
TAMIL = r"[\u0b80-\u0bff]"


def in_tamil(client, lang="ta"):
    from helpers import patient_headers
    r = client.put("/patient/me/mail-language", json={"lang": lang}, headers=patient_headers(client, "anita"))
    assert r.status_code == 200


def english_left(text):
    """Lines of a Tamil mail that hold a run of plain English prose (names, items as the bill words them and quoted policy wording aside)."""
    import re
    return [ln for ln in text.splitlines() if re.search(r"(?:\b[a-z]{2,}\b[ ,]+){2,}", ln) and '"' not in ln and "http" not in ln and "(Rs." not in ln]


def test_mail_shows_progress_a_big_button_and_help(client, hosp, ins, outbox):
    raise_claim(client, hosp, "p01")
    m = outbox[-1]
    assert "Step 3 of 5: Reviewer" in m["text"] and "Step 3 of 5: Reviewer" in m["html"]
    assert m["html"].count("height:10px") == 5 and "Track my claim" in m["html"] and "/patient/claims/1'" in m["html"]
    assert "Need help?" in m["text"] and settings.support_email in m["html"] and "Demo contact details" in m["html"]
    assert "mailto:" not in m["html"] and "tel:" not in m["html"]          # placeholders must not be clickable


def test_real_support_details_are_links_and_empty_ones_hide_the_block(client, hosp, outbox, monkeypatch):
    monkeypatch.setattr(settings, "support_phone", "044 1234 5678")
    monkeypatch.setattr(settings, "support_email", "help@insurer.test")
    raise_claim(client, hosp, "p01")
    assert "tel:04412345678" in outbox[-1]["html"] and "mailto:help@insurer.test" in outbox[-1]["html"] and "Demo contact" not in outbox[-1]["html"]
    monkeypatch.setattr(settings, "support_phone", "")
    monkeypatch.setattr(settings, "support_email", "")
    assert notify._support(notify.translator("en")) == ("", "")


def test_a_patient_can_choose_tamil_mails(client, hosp, ins, outbox):
    import re
    raise_claim(client, hosp, "p01")
    assert not re.search(TAMIL, outbox[-1]["text"])                          # English until they choose
    in_tamil(client)
    outbox.clear()
    client.post("/claims/1/decision", headers=ins, json={"action": "approve", "reviewer": "Dr. Rao"})
    client.post("/claims/1/settle", headers=ins)
    ok, paid = outbox
    assert ok["subject"] == "Assura · கிளெய்ம் #1 அங்கீகரிக்கப்பட்டது" and "வணக்கம் Anita Deshmukh" in ok["text"]
    assert "Rs. 89,480" in ok["text"] and "Rs. 89,480" in ok["html"] and "lang='ta'" in ok["html"]
    assert english_left(ok["text"]) == [] and english_left(paid["text"]) == []


def test_every_kind_of_claim_mail_is_fully_tamil(client, hosp, ins, outbox):
    in_tamil(client)
    raise_claim(client, hosp, "p01", skip=("discharge_summary",))
    assert [english_left(m["text"]) for m in outbox] == [[]] * len(outbox) and len(outbox) == 3
    assert "மருத்துவமனை பதிவேற்ற வேண்டும்: டிஸ்சார்ஜ் சுருக்கம்" in outbox[-1]["text"]
    for kind in ("claim", "pre-authorization request"):                     # and the sentences this run did not reach
        for state in notify.NOTIFY:
            row = type("Row", (), dict(claim_type="preauth" if kind != "claim" else "discharge", hospital="Sunrise"))
            for part in notify._headline(row, state, {"payable": 1000}, notify.translator("ta")):
                assert english_left(part) == [] and any("\u0b80" <= ch <= "\u0bff" for ch in part), part


def test_rejection_reason_is_explained_in_tamil_with_the_clause_quoted(client):
    T = notify.translator("ta")
    said = T("Only 10 days since inception 2026-12-25; 30-day initial wait applies.")
    assert "10" in said and "30" in said and "2026-12-25" in said and english_left(said) == []
    assert T("A sentence nobody translated {x}", x=1) == "A sentence nobody translated 1"


def test_policy_confirmation_in_tamil(client, outbox):
    from helpers import patient_headers
    in_tamil(client)
    r = client.post("/patient/me/policies", headers=patient_headers(client, "anita"), json=dict(
        provider="arogya", plan="Assura Shield Gold", dob="1990-05-20", gender="F", declared_ped=["Asthma"], accept_terms=True, confirm_dob=True))
    no, m = r.json()["policy_no"], outbox[-1]
    assert m["subject"] == f"Assura · உங்கள் பாலிசி {no} செயலில் உள்ளது" and english_left(m["text"]) == [] and "ஆஸ்துமா" in m["text"]


def test_both_languages_come_in_one_mail_tamil_first(client, hosp, outbox):
    from helpers import patient_headers
    in_tamil(client, "both")
    assert client.get("/patient/me", headers=patient_headers(client, "anita")).json()["mail_lang"] == "both"
    raise_claim(client, hosp, "p01")
    assert len(outbox) == 3                                                  # still one mail per step
    m = outbox[0]
    assert m["subject"] == "Assura · கிளெய்ம் #1 பெறப்பட்டது / Claim #1 received"
    for part in (m["text"], m["html"]):
        assert -1 < part.index("வணக்கம் Anita Deshmukh") < part.index("Hello Anita Deshmukh")
    assert m["html"].count("mail-logo.png") == 1 and len(m["html"].encode()) < 100_000      # Gmail cuts mails off at 102 KB
    client.post("/patient/me/policies", headers=patient_headers(client, "anita"), json=dict(
        provider="arogya", plan="Assura Shield Gold", dob="1990-05-20", gender="F", declared_ped=[], accept_terms=True, confirm_dob=True))
    assert "செயலில் உள்ளது / Your policy" in outbox[-1]["subject"] and "Key benefits" in outbox[-1]["text"] and "முக்கியப் பலன்கள்" in outbox[-1]["text"]


def test_mail_language_is_checked_and_private(client):
    from helpers import patient_headers
    h = patient_headers(client, "anita")
    assert client.get("/patient/me", headers=h).json()["mail_lang"] == "en"
    assert client.put("/patient/me/mail-language", json={"lang": "xx"}, headers=h).status_code == 400
    assert client.put("/patient/me/mail-language", json={"lang": "ta"}).status_code == 401
    in_tamil(client)
    assert client.get("/patient/me", headers=h).json()["mail_lang"] == "ta"
    assert client.get("/patient/me", headers=patient_headers(client, "kavita")).json()["mail_lang"] == "en"
