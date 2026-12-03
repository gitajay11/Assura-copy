"""Every way a claim can run for AJAYKUMAR A, end to end: hospital upload, insurer decision, patient portal and patient e-mail.
SMTP is faked. After each step the last e-mail and the patient portal must tell the same story, and they must reach the
policy holder the hospital declared (never somebody else, whatever the documents say)."""
from pathlib import Path

import pytest

from app import notify
from app.config import settings
from tests.helpers import files_of, hospital_headers, insurer_headers

UPLOADS = Path(__file__).resolve().parents[2] / "sample_uploads"
AJAY, NILA = "ajaystark01@gmail.com", "nila@example.com"
# (folder, hospital, provider, policy)
GOLD_CLEAN = ("a01_ajay_gold_clean", "sunrise", "arogya", "ASR-HLT-26-0150")
SILVER_CLEAN = ("a03_ajay_silver_clean", "sunrise", "jeevan", "ASR-HLT-26-0153")
PLAT_CLEAN = ("a05_ajay_platinum_clean", "sunrise", "arogya", "ASR-HLT-26-0154")
FLAWED = [("a02_ajay_gold_flawed", "medplus", "jeevan", "ASR-HLT-26-0151"),
          ("a04_ajay_silver_flawed", "medplus", "arogya", "ASR-HLT-26-0152"),
          ("a06_ajay_platinum_flawed", "medplus", "jeevan", "ASR-HLT-26-0155")]
RECEIVED = ["received", "documents being checked", "with an insurance reviewer"]


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "smtp_host", "smtp.test")
    monkeypatch.setattr(notify, "send_smtp", lambda to, subject, text, html: sent.append(dict(to=to, subject=subject, text=text, html=html)))
    return sent


def patient(client, ident=AJAY, pw="0987654321"):
    r = client.post("/patient/login", json={"identifier": ident, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def files_for(folder):
    return [("files", (p.name, p.read_bytes())) for p in sorted((UPLOADS / folder).iterdir())]


class Run:
    """One claim being driven through the portals."""

    def __init__(self, client, outbox, case, files=None, declared_provider=None, **form):
        folder, hospital, provider, policy = case
        self.c, self.out, self.provider = client, outbox, provider
        self.hosp = hospital_headers(client, hospital)
        r = client.post("/hospital/claims", headers=self.hosp, data={"provider": declared_provider or provider, "policy_no": policy,
                        "claim_type": "discharge", **form}, files=files or files_for(folder))
        assert r.status_code == 201, r.text
        self.id = r.json()["id"]
        self.me = patient(client)
        self.provider = client.get(f"/hospital/claims/{self.id}", headers=self.hosp).json()["provider"]          # the insurer the policy master assigns (what the documents name)
        self.ins = self._ins()

    def _ins(self):
        return insurer_headers(self.c, self.provider)

    def decide(self, action, **kw):
        r = self.c.post(f"/claims/{self.id}/decision", headers=self.ins, json={"action": action, "reviewer": "Dr. Rao", **kw})
        assert r.status_code == 200, r.text
        return r.json()

    def settle(self):
        r = self.c.post(f"/claims/{self.id}/settle", headers=self.ins)
        assert r.status_code == 200, r.text

    def add_docs(self, files):
        r = self.c.post(f"/hospital/claims/{self.id}/documents", headers=self.hosp, files=files)
        assert r.status_code == 200, r.text

    # ---- what the patient sees
    def portal(self):
        r = self.c.get(f"/patient/me/claims/{self.id}", headers=self.me)
        assert r.status_code == 200, (r.status_code, r.text)
        return r.json()

    def listed(self, headers=None):
        return {x["id"]: x for x in self.c.get("/patient/me/claims", headers=headers or self.me).json()}

    def subjects(self):
        return [m["subject"].split(f"#{self.id} ", 1)[1] for m in self.out if f"#{self.id} " in m["subject"]]

    def last(self):
        return [m for m in self.out if f"#{self.id} " in m["subject"]][-1]

    def agree(self, state, suffix, bucket):
        """The portal, the list on the dashboard and the newest e-mail must all say the same thing."""
        p = self.portal()
        assert p["state"] == state and p["bucket"] == bucket, (p["state"], p["bucket"])
        assert self.listed()[self.id]["state"] == state
        assert self.last()["subject"].endswith(suffix) and self.last()["to"] == AJAY
        return p


def test_gold_clean_claim_approved_then_settled(client, outbox):
    r = Run(client, outbox, GOLD_CLEAN)
    assert r.subjects() == RECEIVED
    r.agree("REVIEWER_QUEUE", "with an insurance reviewer", "active")
    r.decide("approve")
    p = r.agree("APPROVED", "approved", "active")
    assert p["payable"] == 89480 and "Insurer pays: Rs. 89,480" in r.last()["text"]
    r.settle()
    p = r.agree("SETTLEMENT", "payment released", "completed")
    assert r.subjects() == RECEIVED + ["approved", "payment released"]
    assert "settled" in r.last()["text"] and "Payment released" in r.last()["text"]
    assert {m["to"] for m in outbox} == {AJAY}


@pytest.mark.parametrize("case", [SILVER_CLEAN, PLAT_CLEAN], ids=["silver", "platinum"])
def test_every_plan_runs_clean_to_settlement(client, outbox, case):
    r = Run(client, outbox, case)
    r.decide("approve")
    r.settle()
    r.agree("SETTLEMENT", "payment released", "completed")
    assert r.subjects() == RECEIVED + ["approved", "payment released"]


@pytest.mark.parametrize("case", FLAWED, ids=[c[0] for c in FLAWED])
def test_flawed_claim_rejected_reaches_the_patient_by_mail_and_in_the_portal(client, outbox, case):
    r = Run(client, outbox, case)
    r.agree("REVIEWER_QUEUE", "with an insurance reviewer", "active")
    r.decide("reject", reason="Room rent and duplicate billing", patient_note="Please ask the hospital to correct the bill.")
    p = r.agree("REJECTED", "rejected", "rejected")
    assert r.subjects() == RECEIVED + ["rejected"]
    assert "Please ask the hospital to correct the bill." in r.last()["text"] and "appeal" in r.last()["text"]
    assert p["rejection"]["reviewer_note"] == "Please ask the hospital to correct the bill."
    assert r.id in r.listed() and r.last()["to"] == AJAY


@pytest.mark.parametrize("case", FLAWED, ids=[c[0] for c in FLAWED])
def test_flawed_claim_approved_in_part_after_the_high_risk_confirmation(client, outbox, case):
    r = Run(client, outbox, case)
    r.decide("approve", confirm_high_risk=True)
    p = r.agree("APPROVED", "approved", "active")
    assert 0 < p["payable"] < p["breakdown"]["claimed"] and "You pay:" in r.last()["text"]
    assert "Not covered in this claim" in r.last()["text"]          # the room-rent and duplicate deductions are listed
    r.settle()
    r.agree("SETTLEMENT", "payment released", "completed")


def test_reviewer_query_goes_to_the_hospital_and_the_claim_comes_back(client, outbox):
    r = Run(client, outbox, GOLD_CLEAN)
    r.decide("query", query_text="Send the implant sticker", reason="AI said approve; one more document needed")
    p = r.agree("AWAITING_HOSPITAL", "waiting for the hospital", "active")
    assert "Send the implant sticker" in r.last()["text"] and p["owner"] == "Hospital"
    r.add_docs(files_for(GOLD_CLEAN[0])[:1])
    r.agree("REVIEWER_QUEUE", "with an insurance reviewer", "active")
    r.decide("approve")
    r.settle()
    r.agree("SETTLEMENT", "payment released", "completed")
    assert r.subjects() == RECEIVED + ["waiting for the hospital", "with an insurance reviewer", "approved", "payment released"]


def test_missing_document_loop_then_rejection(client, outbox):
    files = [f for f in files_for(GOLD_CLEAN[0]) if not f[1][0].startswith("discharge")]
    r = Run(client, outbox, GOLD_CLEAN, files=files)
    p = r.agree("AWAITING_HOSPITAL", "waiting for the hospital", "active")
    assert "discharge summary" in p["pending_action"] and "discharge summary" in r.last()["text"]
    r.add_docs([f for f in files_for(GOLD_CLEAN[0]) if f[1][0].startswith("discharge")])
    r.agree("REVIEWER_QUEUE", "with an insurance reviewer", "active")
    r.decide("reject", reason="Not covered after review", patient_note="Details to follow")
    r.agree("REJECTED", "rejected", "rejected")
    assert r.subjects() == RECEIVED[:2] + ["waiting for the hospital", "with an insurance reviewer", "rejected"]


def test_documents_of_another_patient_never_move_the_claim_to_that_patient(client, outbox):
    """The bug that was reported: the hospital declared Ajay's policy, the bill and discharge summary were Nila's. The claim was
    mailed to Nila and shown in Nila's portal, and the rejection never reached Ajay."""
    mixed = [f for f in files_for("n02_nila_set_B_flawed") if f[1][0] in ("bill.pdf", "discharge_summary.pdf")] + \
            [f for f in files_for(GOLD_CLEAN[0]) if f[1][0] in ("id_proof.pdf", "preauth_form.pdf")]
    r = Run(client, outbox, GOLD_CLEAN, files=mixed)
    nila = patient(client, NILA, "Nila#2026")
    assert r.id in r.listed() and r.id not in r.listed(nila)
    assert client.get(f"/patient/me/claims/{r.id}", headers=nila).status_code == 403
    assert {m["to"] for m in outbox} == {AJAY}                           # every update, from the first, went to Ajay
    r.decide("reject", reason="The documents belong to different people", patient_note="mismatch")
    p = r.agree("REJECTED", "rejected", "rejected")
    titles = [x["title"] for x in p["rejection"]["reasons"]]
    assert "The documents do not match" in titles and "The documents do not match" in r.last()["text"]
    assert r.id not in r.listed(nila)


def test_the_policy_page_counts_the_claim_on_the_declared_policy_only(client, outbox):
    r = Run(client, outbox, GOLD_CLEAN)
    mine = {p["policy_no"]: p for p in client.get("/patient/me", headers=r.me).json()["policies"]}
    assert mine["ASR-HLT-26-0150"]["claims"] == 1 and mine["ASR-HLT-26-0151"]["claims"] == 0


PRE_CLEAN = ("a07_ajay_preauth_clean", "sunrise", "arogya", "ASR-HLT-26-0150")
PRE_WAITING = ("a08_ajay_preauth_waiting_period", "sunrise", "jeevan", "ASR-HLT-26-0151")


def test_a_preauthorization_is_mailed_through_approval_and_never_settles(client, outbox):
    r = Run(client, outbox, PRE_CLEAN, claim_type="preauth")
    assert r.subjects() == RECEIVED and "pre-authorization" in r.last()["text"].lower()
    r.decide("approve")
    p = r.agree("APPROVED", "approved", "completed")          # a pre-authorization is complete once the limit is issued
    assert p["claim_type"] == "preauth" and r.last()["subject"].startswith("Assura · Pre-authorization")
    assert "Cashless limit approved" in r.last()["text"] and "discharge claim" in r.last()["text"]
    assert client.post(f"/claims/{r.id}/settle", headers=r.ins).status_code == 400
    assert r.subjects() == RECEIVED + ["approved"]


def test_a_preauthorization_inside_a_waiting_period_is_rejected_with_the_reason_in_the_mail(client, outbox):
    r = Run(client, outbox, PRE_WAITING, claim_type="preauth")
    r.decide("reject")                                         # the AI itself recommends rejecting: no override reason needed
    p = r.agree("REJECTED", "rejected", "rejected")
    assert "Waiting period for this treatment" in [x["title"] for x in p["rejection"]["reasons"]]
    assert "Waiting period for this treatment" in r.last()["text"] and "clause 3.3" in r.last()["text"]
    assert r.subjects() == RECEIVED + ["rejected"]


def test_a_policy_holder_without_an_account_is_logged_not_mailed_and_the_claim_still_runs(client, outbox):
    hosp = hospital_headers(client, "sunrise")
    r = client.post("/hospital/claims", headers=hosp, data={"provider": "arogya", "policy_no": "ASR-HLT-22-0107"},
                    files=files_of("p07"))
    assert r.status_code == 201 and r.json()["state"] == "REVIEWER_QUEUE"
    assert outbox == []
    rows = client.get(f"/claims/{r.json()['id']}/emails", headers=insurer_headers(client, "arogya")).json()
    assert rows and {x["status"] for x in rows} == {"skipped"} and "No patient e-mail" in rows[0]["error"]
