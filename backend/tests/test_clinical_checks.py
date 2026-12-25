"""Medical necessity, prescription cross-check, pre-auth overrun, policy-document check, pre-auth estimate. No network."""
from datetime import datetime, timedelta, timezone

import pytest

from app import claims
from app.engine import billing, necessity
from app.engine.aggregate import policy_document_flags
from app.engine.payable import compute
from app.engine.refdata import load
from app.schemas import (BillLine, Claim, ClaimState, DocExtraction, DocType, ExtractedField, FlagKind,
                         PacketExtraction)
from app.tracker import tracker

REF = load()
APPENDIX = dict(diagnosis="Acute appendicitis", procedure="Laparoscopic appendectomy")


def claim(**kw):
    return Claim(**{**APPENDIX, **kw})


# ------------------------------------------------------------------ medical necessity
def test_full_evidence_raises_nothing():
    c = claim(clinical_evidence="Presented with right iliac fossa pain and fever. USG abdomen showed inflamed appendix.")
    assert necessity.check(c, REF) == []


def test_no_evidence_at_all_is_a_high_severity_flag_that_cites_the_guideline():
    c = claim(clinical_evidence="Patient was admitted and underwent surgery. Recovery was uneventful. Review in 7 days.")
    (f,) = necessity.check(c, REF)
    assert f.kind == FlagKind.MEDICAL_NECESSITY and f.severity == "high"
    assert "LOS001" in f.evidence and "Acute appendicitis confirmed on clinical exam" in f.evidence
    assert "none of the guideline's admission criteria" in f.message


def test_partial_evidence_is_a_medium_flag_naming_what_is_missing():
    c = claim(clinical_evidence="The patient complained of severe abdominal pain and fever for two days before admission.")
    (f,) = necessity.check(c, REF)
    assert f.severity == "medium" and "investigation" in f.message and "symptoms" not in f.message


def test_unreadable_or_missing_clinical_notes_are_flagged_for_a_reviewer():
    for text in ("", "   ", "scanned"):
        (f,) = necessity.check(claim(clinical_evidence=text), REF)
        assert f.severity == "medium" and "No readable clinical notes" in f.message


def test_short_terms_match_whole_words_only():
    # 'ph' must not be satisfied by 'phacoemulsification'; DKA needs real acidosis evidence
    c = Claim(diagnosis="Diabetic ketoacidosis", procedure="Medical management",
              clinical_evidence="Patient with raised glucose. Planned phacoemulsification next month. Noted in the file.")
    (f,) = necessity.check(c, REF)
    assert "acidosis" in f.message
    ok = Claim(diagnosis="Diabetic ketoacidosis", procedure="Medical management",
               clinical_evidence="Blood glucose 540, arterial pH 7.12, ketonuria present on admission to the unit.")
    assert necessity.check(ok, REF) == []


def test_procedures_without_an_evidence_rule_or_guideline_are_not_checked():
    assert necessity.check(Claim(diagnosis="Aesthetic nasal profile", procedure="Rhinoplasty (cosmetic)",
                                 clinical_evidence="x" * 100), REF) == []
    assert necessity.check(Claim(diagnosis="Something unusual", procedure="Unlisted procedure",
                                 clinical_evidence="x" * 100), REF) == []


# ------------------------------------------------------------------ prescription cross-check
def line(desc, amt=500, cat="pharmacy"):
    return BillLine(description=desc, category=cat, qty=1, unit_price=amt, amount=amt)


def test_billed_drug_missing_from_the_prescription_is_flagged():
    c = claim(medications=["Inj. Ceftriaxone 1 g", "Inj. Pantoprazole"],
              bill_lines=[line("Inj. Ceftriaxone 1g"), line("Inj. Meropenem 1g", 2850), line("IV Normal Saline 500ml"),
                          line("CBC", 450, "lab")])
    flags = billing.prescription_flags(c, REF)
    assert [f.message.split(" (")[0] for f in flags] == ["Inj. Meropenem 1g"]       # saline and lab lines are not drugs to match
    assert flags[0].kind == FlagKind.BILLING and "prescribed:" in flags[0].evidence


def test_prescription_check_only_runs_when_a_prescription_was_submitted():
    c = claim(bill_lines=[line("Inj. Meropenem 1g", 2850)])
    assert billing.prescription_flags(c, REF) == []


def test_drug_names_survive_formatting_differences():
    c = claim(medications=["Moxifloxacin 0.5% eye drops"], bill_lines=[line("Eye drops - Moxifloxacin 0.5%", 360)])
    assert billing.prescription_flags(c, REF) == []


# ------------------------------------------------------------------ pre-authorisation estimate vs final bill
def test_final_bill_far_above_the_preauth_estimate_is_flagged():
    over = billing.preauth_overrun_flags(claim(estimated_cost=80000, bill_total=110000), REF)
    assert len(over) == 1 and "38% above" in over[0].message
    assert billing.preauth_overrun_flags(claim(estimated_cost=80000, bill_total=99000), REF) == []      # within 25%
    assert billing.preauth_overrun_flags(claim(bill_total=99000), REF) == []                             # no estimate on file


# ------------------------------------------------------------------ policy document vs insurer record
def packet_with_policy(**fields):
    f = {k: ExtractedField(name=k, value=v, confidence=0.95, source_doc="policy") for k, v in fields.items()}
    return PacketExtraction(docs={"policy": DocExtraction(doc_type=DocType.POLICY, source_file="p.pdf", fields=f)})


def test_policy_document_must_agree_with_the_insurers_record():
    pol = REF.policies["ASR-HLT-24-0101"]
    ok = packet_with_policy(sum_insured=500000.0, holder_name="Anita Deshmukh", period_start="2026-04-01",
                            period_end="2027-03-31")
    assert policy_document_flags(ok, pol) == []
    (f,) = policy_document_flags(packet_with_policy(sum_insured=300000.0, holder_name="Anita Deshmukh"), pol)
    assert f.kind == FlagKind.MISMATCH and f.severity == "high" and "3,00,000" in f.evidence and "5,00,000" in f.evidence
    (g,) = policy_document_flags(packet_with_policy(holder_name="Someone Else", period_end="2026-12-31"), pol)
    assert "holder" in g.evidence and "period end" in g.evidence
    assert policy_document_flags(PacketExtraction(), pol) == []                                         # no policy document: nothing to compare


# ------------------------------------------------------------------ pre-auth cashless limit
def test_preauth_limit_applies_copay_and_sublimit_to_the_estimate():
    pol = REF.policies["ASR-HLT-21-0102"]                                    # sum insured 5 lakh
    senior = Claim(diagnosis="Senile cataract", procedure="Phacoemulsification", patient_dob="1959-02-09",
                   admission_date="2026-12-01", estimated_cost=30000)
    bd, _ = compute(senior, REF, pol, estimate_only=True)
    assert bd.claimed == 30000 and bd.payable == 27000 and bd.patient_owes == 3000          # 10% co-pay at 60+
    assert [d["clause_id"] for d in bd.disallowed] == ["7.1"]
    big = Claim(diagnosis="Senile cataract", procedure="Phacoemulsification", patient_dob="1990-01-01",
                admission_date="2026-12-01", estimated_cost=60000)
    bd, _ = compute(big, REF, pol, estimate_only=True)
    assert bd.payable == 40000 and bd.disallowed[0]["clause_id"] == "5.3"                    # cataract sub-limit


# ------------------------------------------------------------------ tracker and patient estimate
def test_preauth_tracker_has_no_settlement_stage_and_is_complete_when_approved():
    t = tracker(ClaimState.APPROVED, datetime.now(timezone.utc) - timedelta(days=5), [], "", kind="preauth")
    assert [s["label"] for s in t["stages"]][-1] == "Authorization decision" and len(t["stages"]) == 4
    assert t["stages"][-1]["status"] == "done" and t["delay_reason"] == ""                   # never "overdue" once authorised
    d = tracker(ClaimState.APPROVED, datetime.now(timezone.utc) - timedelta(days=5), [], "", kind="discharge")
    assert d["delay_reason"].startswith("Overdue by 5 day(s)") and len(d["stages"]) == 5


def test_a_preauth_is_completed_for_the_patient_once_approved_but_a_claim_is_not():
    assert claims.bucket("APPROVED", "preauth") == "completed" and claims.bucket("APPROVED", "discharge") == "active"
    assert claims.bucket("SETTLEMENT") == "completed" and claims.bucket("REJECTED", "preauth") == "rejected"


# ------------------------------------------------------------------ a stay that has not happened yet
def _p01(kind=None, today=None):
    from pathlib import Path
    from app.engine.aggregate import evaluate
    from app.extract.pipeline import process_packet
    from app.schemas import ClaimType
    folder = next((Path(__file__).resolve().parents[2] / "data" / "packets").glob("p01_*"))
    pe = process_packet(folder)
    return pe, evaluate(pe, kind or ClaimType.DISCHARGE, today=today)


def test_future_dates_go_to_the_reviewer_as_a_query():
    from datetime import date, timedelta
    pe, ev = _p01()
    assert not [f for f in ev.flags if f.kind.value == "FUTURE_DATE"] and ev.decision.recommendation.value == "APPROVE"
    before = date.fromisoformat(pe.claim.admission_date) - timedelta(days=1)
    ev = _p01(today=before)[1]
    f = next(f for f in ev.flags if f.kind.value == "FUTURE_DATE")
    assert f.severity == "high" and f"admission {pe.claim.admission_date}" in f.evidence and before.isoformat() in f.evidence
    assert ev.decision.recommendation.value == "QUERY" and ev.decision.needs_reviewer and ev.decision.risk_score >= 0.8


def test_today_is_not_the_future_and_a_planned_admission_is_fine():
    from datetime import date
    from app.engine.aggregate import future_date_flag
    from app.schemas import ClaimType
    pe, _ = _p01()
    assert future_date_flag(pe.claim, date.fromisoformat(pe.claim.discharge_date)) is None
    f = future_date_flag(pe.claim, date.fromisoformat(pe.claim.admission_date))       # admitted today, discharge still ahead
    assert f and "admission" not in f.evidence.split(";")[0] and "discharge" in f.evidence
    ev = _p01(ClaimType.PREAUTH, date(2020, 1, 1))[1]
    assert not [f for f in ev.flags if f.kind.value == "FUTURE_DATE"]


def test_patient_is_told_when_a_future_date_was_the_reason():
    import json
    from app.claims import rejection_summary
    from app.mailtext import translator
    from app.models import ClaimRow
    row = ClaimRow(state="REJECTED", decision_json=json.dumps(dict(flags=[dict(kind="FUTURE_DATE", message="The admission or discharge date is in the future")])))
    r = rejection_summary(row)["reasons"]
    assert len(r) == 1 and "after the patient has left" in r[0]["detail"]
    assert all(translator("ta")(r[0][k]) != r[0][k] for k in ("title", "detail"))
