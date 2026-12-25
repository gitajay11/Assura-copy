"""A patient appeals a rejected claim: who may, until when, who decides, and what everybody then sees."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlmodel import Session, select

from app import claims, models, notify
from app.models import AppealFile, ClaimRow, EmailLog
from app.schemas import ClaimState as S
from helpers import hospital_headers, insurer_headers, patient_headers, raise_claim

WHY = "My doctor says the cataract came from an accident, so the waiting period should not apply."
NOTE = "The hospital papers do not mention an accident, so the 24-month waiting period still applies."
PDF = ("files", ("doctor letter.pdf", b"%PDF-1.4 letter", "application/pdf"))


@pytest.fixture
def ctx(client):
    """Kavita's cataract claim, rejected by Asha for the waiting period."""
    h, i, p = hospital_headers(client), insurer_headers(client), patient_headers(client, "kavita")
    cid = raise_claim(client, h, "p05").json()["id"]
    r = decide(client, i, cid, "reject", "Asha Rao")
    assert r.status_code == 200, r.text
    return client, cid, h, i, p


def decide(client, i, cid, action, who, **extra):
    return client.post(f"/claims/{cid}/decision", headers=i, json=dict(action=action, reviewer=who, confirm_high_risk=True, **extra))


def appeal(client, p, cid, reason=WHY, files=()):
    return client.post(f"/patient/me/claims/{cid}/appeal", headers=p, data={"reason": reason}, files=list(files) or None)


def test_appeal_goes_back_to_the_reviewer_queue_with_its_reason_and_files(ctx):
    client, cid, h, i, p = ctx
    before = client.get(f"/patient/me/claims/{cid}", headers=p).json()
    assert before["appeal"]["can_appeal"] and before["appeal"]["until"]
    r = appeal(client, p, cid, files=[PDF])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["state"] == "REVIEWER_QUEUE" and d["bucket"] == "active" and d["appeal"]["status"] == "open"
    assert d["pending_action"] == "Appeal: waiting for a different reviewer to decide"
    assert "Asha" not in r.text                                  # the reviewer's name is internal
    c = client.get(f"/claims/{cid}", headers=i).json()
    a = c["evaluation"]["appeal"]
    assert c["appeal"] == "open" and a["reason"] == WHY and a["files"] == ["doctor letter.pdf"]
    assert a["first_decision"]["reviewer"].startswith("Asha Rao")
    assert {"appeal_raised", "state_change"} <= {x["action"] for x in c["audit"] if x["actor"] == "patient"}
    assert client.get(f"/hospital/claims/{cid}", headers=h).json()["appeal"] == "open"


def test_appeal_files_open_for_the_patient_and_the_insurer_only_and_never_reach_extraction(ctx):
    client, cid, h, i, p = ctx
    appeal(client, p, cid, files=[PDF])
    for url, who in [(f"/patient/me/claims/{cid}", p), (f"/claims/{cid}", i)]:
        r = client.get(f"{url}/appeal-files/doctor letter.pdf", headers=who)
        assert r.status_code == 200 and r.content == PDF[1][1] and r.headers["content-type"] == "application/pdf"
        assert client.get(f"{url}/appeal-files/other.pdf", headers=who).status_code == 404
    assert client.get(f"/claims/{cid}/appeal-files/doctor letter.pdf", headers=insurer_headers(client, "jeevan")).status_code == 403
    assert client.get(f"/patient/me/claims/{cid}/appeal-files/doctor letter.pdf", headers=patient_headers(client, "anita")).status_code == 403
    assert "doctor letter.pdf" not in {f.name for f in claims.claim_dir(cid).iterdir()}


def test_the_reviewer_who_rejected_cannot_decide_the_appeal(ctx):
    client, cid, h, i, p = ctx
    appeal(client, p, cid)
    for name in ("Asha Rao", " asha  rao "):
        r = decide(client, i, cid, "approve", name, reason="looks fine now")
        assert r.status_code == 400 and "different reviewer" in r.json()["detail"]


def test_appeal_accepted_pays_the_claim(ctx):
    client, cid, h, i, p = ctx
    appeal(client, p, cid)
    assert decide(client, i, cid, "approve", "Ravi Menon").status_code == 400      # against the AI: a reason is still needed
    r = decide(client, i, cid, "approve", "Ravi Menon", reason="Accident confirmed by the treating doctor")
    assert r.status_code == 200, r.text
    d = client.get(f"/patient/me/claims/{cid}", headers=p).json()
    assert d["state"] == "APPROVED" and d["appeal"]["status"] == "approved" and d["payable"] > 0
    assert client.post(f"/claims/{cid}/settle", headers=i).json()["state"] == "SETTLEMENT"


def test_appeal_turned_down_needs_an_explanation_and_cannot_be_repeated(ctx):
    client, cid, h, i, p = ctx
    appeal(client, p, cid)
    r = decide(client, i, cid, "reject", "Ravi Menon")
    assert r.status_code == 400 and "explanation for the patient" in r.json()["detail"]
    assert decide(client, i, cid, "reject", "Ravi Menon", patient_note=NOTE).status_code == 200
    d = client.get(f"/patient/me/claims/{cid}", headers=p).json()
    assert d["state"] == "REJECTED" and d["appeal"]["status"] == "rejected" and not d["appeal"]["can_appeal"]
    assert "Ombudsman" in d["pending_action"] and d["rejection"]["reviewer_note"] == NOTE
    r = appeal(client, p, cid)
    assert r.status_code == 400 and "already been appealed" in r.json()["detail"]


def test_a_query_during_the_appeal_keeps_the_appeal(ctx):
    client, cid, h, i, p = ctx
    appeal(client, p, cid)
    assert decide(client, i, cid, "query", "Ravi Menon", reason="need the first consultation note", query_text="Was there an accident?").status_code == 200
    d = client.get(f"/patient/me/claims/{cid}", headers=p).json()
    assert d["state"] == "AWAITING_HOSPITAL" and d["appeal"]["status"] == "open"
    from helpers import files_of
    r = client.post(f"/hospital/claims/{cid}/documents", headers=h, files=files_of("p05")[:1])
    assert r.status_code == 200 and r.json()["state"] == "REVIEWER_QUEUE" and r.json()["appeal"] == "open"
    assert decide(client, i, cid, "reject", "Asha Rao", patient_note=NOTE).status_code == 400      # still a different reviewer


@pytest.mark.parametrize("reason,files,words", [("too short", [], "at least"), ("x" * 2001, [], "under 2000"),
                                               (WHY, [("files", ("a.exe", b"MZ"))], "Unsupported"),
                                               (WHY, [("files", (f"{n}.pdf", b"%PDF")) for n in range(6)], "Too many")])
def test_a_bad_appeal_is_refused_and_changes_nothing(ctx, reason, files, words):
    client, cid, h, i, p = ctx
    r = appeal(client, p, cid, reason, files)
    assert r.status_code == 400 and words in r.json()["detail"]
    with Session(models.engine) as s:
        assert s.get(ClaimRow, cid).state == "REJECTED" and not s.exec(select(AppealFile)).all()


def test_only_the_patients_own_rejected_claim_within_the_time_limit(ctx):
    client, cid, h, i, p = ctx
    assert client.post(f"/patient/me/claims/{cid}/appeal", data={"reason": WHY}).status_code == 401
    assert appeal(client, patient_headers(client, "anita"), cid).status_code == 403
    with Session(models.engine) as s:
        row = s.get(ClaimRow, cid)
        row.updated_at = datetime.now(timezone.utc) - timedelta(days=31)
        s.add(row)
        s.commit()
    assert not client.get(f"/patient/me/claims/{cid}", headers=p).json()["appeal"]["can_appeal"]
    r = appeal(client, p, cid)
    assert r.status_code == 400 and "within 30 days" in r.json()["detail"]


def test_a_claim_that_is_not_rejected_cannot_be_appealed(client):
    h, p = hospital_headers(client), patient_headers(client)
    cid = raise_claim(client, h, "p01").json()["id"]
    assert client.get(f"/patient/me/claims/{cid}", headers=p).json()["appeal"] is None
    assert appeal(client, p, cid).status_code == 400


def test_no_appeal_when_the_hospital_already_sent_the_treatment_again(ctx):
    client, cid, h, i, p = ctx
    again = raise_claim(client, h, "p05").json()["id"]
    r = appeal(client, p, cid)
    assert r.status_code == 400 and f"claim {again}" in r.json()["detail"]


def test_mails_and_assistant_speak_about_the_appeal(ctx):
    client, cid, h, i, p = ctx
    from app import assistant
    fact = lambda: assistant.facts(client.get("/patient/me/claims", headers=p).json(), [])["claims"][0]
    assert "can_appeal_until" in fact()
    last = lambda: s.exec(select(EmailLog).where(EmailLog.claim_id == cid).order_by(EmailLog.id.desc())).first()
    with Session(models.engine) as s:
        assert "within 30 days" in last().body_text
        appeal(client, p, cid)
        assert "appeal with a new reviewer" in last().subject and "different insurance reviewer" in last().body_text
        assert "has appealed" in fact()["appeal"]
        for lang in ("en", "ta"):                                       # every line of the Tamil mail is translated
            text = notify.build(s, s.get(ClaimRow, cid), S.REVIEWER_QUEUE, lang)[1]
            assert ("மேல்முறையீடு இப்போது" in text) == (lang == "ta") and ("Your appeal" in text) == (lang == "en")
        decide(client, i, cid, "reject", "Ravi Menon", patient_note=NOTE)
        assert "appeal not accepted" in last().subject and "Ombudsman" in last().body_text and NOTE in last().body_text
        assert "Ombudsman" in fact()["appeal"]


DRAFT = ("Only 10 days since the policy started on 15 Nov 2026; a 30-day initial waiting period applies.\n"
         "Cataract has a 24-month waiting period; only 0 months have passed since 15 Nov 2026.")


def test_appeal_mails_name_the_appeal_translate_the_drafted_note_and_write_dates_one_way(ctx):
    import re
    client, cid, h, i, p = ctx
    client.put("/patient/me/mail-language", headers=p, json={"lang": "both"})
    appeal(client, p, cid)
    decide(client, i, cid, "reject", "Vikram Shah", patient_note=DRAFT + "\nPlease call us. We will help.")
    with Session(models.engine) as s:
        opened, decided = s.exec(select(EmailLog).where(EmailLog.claim_id == cid).order_by(EmailLog.id)).all()[-2:]
    for m in (opened, decided):
        assert not re.search(r"\d{4}-\d{2}-\d{2}", m.subject + m.body_text + m.body_html)
    assert opened.body_text.count("You appealed: with a new reviewer") == 1
    ta, en = decided.body_text.split("-" * 40)
    history = en.split("Timeline")[1]
    assert history.index("Rejected") < history.index("You appealed") < history.index("Appeal not accepted")
    assert "நீங்கள் மேல்முறையீடு செய்தீர்கள்" in ta and "மேல்முறையீடு ஏற்கப்படவில்லை" in ta.split("இதுவரை நடந்தவை")[1]
    assert DRAFT.split("\n")[0] in en
    assert "Only 10 days" not in ta and "15 நவம்பர் 2026 அன்று தொடங்கி 10 நாட்களே" in ta and "24 மாதக்" in ta
    assert "Please call us. We will help." in ta                 # the reviewer's own words are never changed


def test_an_older_note_in_the_engines_words_is_translated_too():
    from app.mailtext import note_text
    old = "Only 2 days since inception 2026-12-24; 30-day initial wait applies. Cataract is under a 24-month waiting period; only 0 months since inception 2026-12-24."
    said = note_text(old, "ta")
    assert "inception" not in said and "applies" not in said and note_text(old, "en") == old
