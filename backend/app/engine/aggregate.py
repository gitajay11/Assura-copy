"""Aggregator: runs every engine and turns the results into one recommendation.

The recommendation is a deterministic function of rule results and flags. A human reviewer finalizes;
the AI never finalizes a rejection (routing.ai_never_finalizes_rejection).
"""
from datetime import date, datetime, timedelta, timezone
from typing import Optional, Sequence

from ..fmt import rs
from ..schemas import (ClaimState, ClaimType, Decision, DocType, Evaluation, Flag, FlagKind, Owner, PacketExtraction,
                       Recommendation as Rec, RuleResult, RuleStatus)
from . import billing, completeness, los, necessity
from .coverage import run_rules
from .payable import compute
from .refdata import RefData, load

ELIGIBILITY = {"R01_POLICY_ACTIVE", "R02_INITIAL_WAIT", "R03_PED_WAIT", "R04_SPECIFIC_WAIT", "R05_EXCLUSION"}
AMOUNT_CLAUSES = {"8.2", "5.1", "5.2", "5.3", "7.2"}   # deductions that make a claim PARTIAL (8.1 / 7.1 are routine)
RISK_ELIGIBILITY, RISK_NETWORK, RISK_PED, RISK_AMOUNT, RISK_DUP_CLAIM = 0.9, 0.7, 0.75, 0.6, 0.95
RISK_BY_SEVERITY = {"high": 0.8, "medium": 0.6, "low": 0.3}


def _norm(s: Optional[str]) -> str:
    return " ".join((s or "").lower().split())


def duplicate_claim_flag(c, prior_claims: Sequence[dict]) -> Optional[Flag]:
    """The same stay claimed before. On the same policy that is a repeat, so reject is recommended. On another policy
    it may be a legitimate claim for the balance, so it goes to the reviewer as a query instead."""
    stay = [p for p in prior_claims
            if p.get("admission_date") == c.admission_date and _norm(p.get("hospital")) == _norm(c.hospital)]
    for p in stay:
        if _norm(p.get("policy_no")) == _norm(c.policy_no):
            return Flag(kind=FlagKind.DUPLICATE, severity="high",
                        message=f"Same policy, hospital and admission date as earlier claim {p.get('claim_id')}",
                        evidence=f"policy {c.policy_no}, admitted {c.admission_date}, {c.hospital}")
    for p in stay:
        born = {p.get("patient_dob"), c.patient_dob} - {None, ""}
        if c.patient_name and _norm(p.get("patient_name")) == _norm(c.patient_name) and len(born) < 2:
            return Flag(kind=FlagKind.DUPLICATE, severity="high",
                        message=f"Same patient, hospital and admission date as claim {p.get('claim_id')} under another policy",
                        evidence=f"{c.patient_name}, admitted {c.admission_date}, {c.hospital}: check it is not paid twice")
    return None


def identity_flags(pe: PacketExtraction, policy: Optional[dict]) -> list[Flag]:
    flags = []
    for cf in pe.conflicts:
        sev = "high" if cf.field in ("patient_name", "patient_dob", "policy_no") else "medium"
        vals = "; ".join(f"{doc}: {v}" for doc, v in cf.values.items())
        flags.append(Flag(kind=FlagKind.MISMATCH, severity=sev,
                          message=f"{cf.field.replace('_', ' ')} differs across documents", evidence=vals))
    c = pe.claim
    if policy and c.patient_name and _norm(policy["holder_name"]) != _norm(c.patient_name):
        flags.append(Flag(kind=FlagKind.MISMATCH, severity="high",
                          message="Patient name does not match the policy holder",
                          evidence=f"claim: {c.patient_name}; policy record: {policy['holder_name']}"))
    return flags


# values the decision rests on: if one of these was read from a photo or scan, a human should look at the original
KEY_FIELDS = ["patient_name", "patient_dob", "patient_age", "policy_no", "admission_date", "discharge_date",
              "room_rent_per_day", "bill_total", "estimated_cost", "diagnosis", "procedure"]


def unclear_flags(pe: PacketExtraction) -> list[Flag]:
    """Handwritten or scanned documents have no text layer to check the reading against, and the model is as sure of a
    wrong digit as of a right one. So say which decisive values came from an image, for the reviewer to check."""
    scans = {t for t, d in pe.docs.items() if not d.text}
    if not scans:
        return []
    shown = [f"{f.name.replace('_', ' ')}: {f.value} (from {f.source_doc.replace('_', ' ')})" for f in pe.claim.fields
             if f.name in KEY_FIELDS and f.value is not None and f.source_doc in scans]
    if not shown:
        return []
    return [Flag(kind=FlagKind.UNCLEAR, severity="low",
                 message="Some values were read from a handwritten or scanned image: check them against the original",
                 evidence="; ".join(shown))]


def policy_document_flags(pe: PacketExtraction, policy: Optional[dict]) -> list[Flag]:
    """If the hospital attached the policy schedule, what it says must agree with the insurer's own record."""
    pd = next((d for d in pe.docs.values() if d.doc_type == DocType.POLICY), None)
    if not pd or not policy:
        return []
    f = {k: v.value for k, v in pd.fields.items() if v.value is not None}
    diffs = []
    if "sum_insured" in f and abs(float(f["sum_insured"]) - float(policy["sum_insured"])) > 1:
        diffs.append(f"sum insured {rs(float(f['sum_insured']))} vs insurer record {rs(float(policy['sum_insured']))}")
    if "holder_name" in f and _norm(f["holder_name"]) != _norm(policy["holder_name"]):
        diffs.append(f"holder '{f['holder_name']}' vs insurer record '{policy['holder_name']}'")
    for k in ("period_start", "period_end"):
        if k in f and str(f[k]) != policy[k]:
            diffs.append(f"{k.replace('_', ' ')} {f[k]} vs insurer record {policy[k]}")
    return [Flag(kind=FlagKind.MISMATCH, severity="high",
                 message="The policy document submitted with the claim does not match the insurer's policy record",
                 evidence="; ".join(diffs))] if diffs else []


def _recommend(rules: list[RuleResult], flags: list[Flag], breakdown) -> Rec:
    by = {r.rule_id: r for r in rules}
    if any(f.kind == FlagKind.DUPLICATE and "earlier claim" in f.message for f in flags):
        return Rec.REJECT
    if any(r.rule_id in ELIGIBILITY and r.status != RuleStatus.PASS for r in rules):
        return Rec.REJECT
    if by["R09_NETWORK"].status == RuleStatus.FAIL:
        return Rec.REIMBURSEMENT
    if any(f.kind == FlagKind.MISMATCH or f.severity == "high" for f in flags):
        return Rec.QUERY
    if any(d["clause_id"] in AMOUNT_CLAUSES for d in breakdown.disallowed):
        return Rec.PARTIAL
    return Rec.APPROVE


def _risk(rules: list[RuleResult], flags: list[Flag], conf: float) -> float:
    parts = [1 - conf, 0.05]
    for r in rules:
        if r.status == RuleStatus.PASS:
            continue
        if r.rule_id in ELIGIBILITY:
            parts.append(RISK_PED if r.status == RuleStatus.REVIEW else RISK_ELIGIBILITY)
        elif r.rule_id == "R09_NETWORK":
            parts.append(RISK_NETWORK)
        else:
            parts.append(RISK_AMOUNT)
    for f in flags:
        parts.append(RISK_DUP_CLAIM if "earlier claim" in f.message else RISK_BY_SEVERITY.get(f.severity, 0.6))
    return round(max(parts), 2)


# the names reviewers read instead of our internal codes (frontend/src/lib/utils.js, CODE_NAMES, says the same)
PLAIN = {
    "R01_POLICY_ACTIVE": "Policy active", "R02_INITIAL_WAIT": "Initial waiting period", "R03_PED_WAIT": "Pre-existing condition wait",
    "R04_SPECIFIC_WAIT": "Waiting period for this treatment", "R05_EXCLUSION": "Exclusion", "R06_ROOM_RENT": "Room rent",
    "R07_PROPORTIONATE": "Proportionate deduction", "R08_SUBLIMIT": "Treatment limit", "R09_NETWORK": "Network hospital",
    "R10_COPAY": "Co-payment", "R11_SI_BALANCE": "Remaining cover", "R12_NON_PAYABLE": "Non-payable items",
    "MISSING_DOC": "Missing document", "BILLING": "Billing", "LOS": "Length of stay", "MISMATCH": "Mismatch", "DUPLICATE": "Duplicate",
    "UNREADABLE": "Unreadable", "MEDICAL_NECESSITY": "Medical necessity", "FUTURE_DATE": "Future date", "UNCLEAR": "Unclear",
}


def _explain(rec: Rec, rules, flags, breakdown, kind: ClaimType = ClaimType.DISCHARGE) -> str:
    bits = [f"{PLAIN[r.rule_id]}: {r.evidence}" for r in rules if r.status != RuleStatus.PASS]
    bits += [f"{PLAIN[f.kind.value]}: {f.message}." for f in flags]
    pre = kind == ClaimType.PREAUTH
    head = {Rec.APPROVE: "Recommend authorising cashless treatment." if pre else "Recommend approval.",
            Rec.PARTIAL: "Recommend authorising a reduced cashless limit." if pre else "Recommend partial payment.",
            Rec.QUERY: "Recommend raising a query with the hospital.",
            Rec.REJECT: "Recommend rejecting the pre-authorization." if pre else "Recommend rejection.",
            Rec.REIMBURSEMENT: "Route to reimbursement (not a network hospital).",
            Rec.AUTO_READY: "Ready for approval."}[rec]
    if rec in (Rec.APPROVE, Rec.PARTIAL, Rec.QUERY) and breakdown:
        head += (f" Cashless limit {rs(breakdown.payable)} against an estimated cost of {rs(breakdown.claimed)}."
                 if pre else f" Payable {rs(breakdown.payable)} of {rs(breakdown.claimed)} claimed.")
    return " ".join([head] + bits) if bits else head + " All checks passed."


def declared_policy_flag(c, declared: Optional[str]) -> Optional[Flag]:
    """The policy number the hospital typed when raising the claim must match the one printed on the documents."""
    if declared and c.policy_no and _norm(declared) != _norm(c.policy_no):
        return Flag(kind=FlagKind.MISMATCH, severity="high",
                    message="Policy number entered by the hospital differs from the documents",
                    evidence=f"entered: {declared}; on documents: {c.policy_no}")
    return None


def future_date_flag(c, today: Optional[date] = None) -> Optional[Flag]:
    """A discharge claim is for a stay that is over, so its dates cannot lie ahead (today is taken in Indian time).
    Not used for a pre-authorization, where a planned admission is normal."""
    now = (today or datetime.now(timezone(timedelta(hours=5, minutes=30))).date()).isoformat()
    ahead = [f"{name} {d}" for name, d in (("admission", c.admission_date), ("discharge", c.discharge_date)) if d and str(d) > now]
    if not ahead:
        return None
    return Flag(kind=FlagKind.FUTURE_DATE, severity="high", message="The admission or discharge date is in the future",
                evidence=f"{', '.join(ahead)}; the claim was checked on {now}")


def evaluate(pe: PacketExtraction, claim_type: ClaimType = ClaimType.DISCHARGE,
             prior_claims: Sequence[dict] = (), ref: Optional[RefData] = None,
             declared_policy_no: Optional[str] = None, approved_elsewhere: float = 0,
             today: Optional[date] = None) -> Evaluation:
    ref = ref or load()
    c = pe.claim
    routing = ref.rules["routing"]
    confs = [f.confidence for f in c.fields if f.value is not None]
    conf = round(min(confs), 3) if confs else 0.0

    unreadable = [Flag(kind=FlagKind.UNREADABLE, severity="medium",
                       message=f"Could not read {x['file']}; a clearer copy is needed.", evidence=x["reason"])
                  for x in pe.failed_files]
    missing = completeness.missing_docs(set(pe.docs), claim_type, ref)
    if missing:
        flags = completeness.completeness_flags(missing, ref) + unreadable
        names = ", ".join(m.replace("_", " ") for m in missing)
        extra = (" Unreadable file(s): " + ", ".join(x["file"] for x in pe.failed_files) + ".") if unreadable else ""
        return Evaluation(
            next_state=ClaimState.INCOMPLETE, owner=Owner.HOSPITAL, missing_docs=missing, flags=flags,
            decision=Decision(recommendation=Rec.QUERY, confidence=conf, risk_score=0.5, needs_reviewer=True,
                              explanation=f"Recommend a query: required document(s) missing ({names}).{extra} "
                                          f"Coverage review is on hold until they arrive."))

    policy = ref.policies.get(c.policy_no or "")
    if policy and approved_elsewhere:     # cover already used by other approved claims is no longer available
        policy = {**policy, "si_utilized": policy.get("si_utilized", 0) + approved_elsewhere}
    breakdown, steps = compute(c, ref, policy, estimate_only=claim_type == ClaimType.PREAUTH)
    rules = run_rules(c, ref, policy, steps)

    flags: list[Flag] = list(unreadable)   # all required documents are present, but tell the reviewer about the bad file
    dup = duplicate_claim_flag(c, prior_claims)
    if dup:
        flags.append(dup)
    decl = declared_policy_flag(c, declared_policy_no)
    if decl:
        flags.append(decl)
    ahead = future_date_flag(c, today) if claim_type == ClaimType.DISCHARGE else None
    if ahead:
        flags.append(ahead)
    flags += (identity_flags(pe, policy) + policy_document_flags(pe, policy) + billing.audit(c, ref)
              + los.check(c, ref) + necessity.check(c, ref) + unclear_flags(pe))

    rec = _recommend(rules, flags, breakdown)
    risk = _risk(rules, flags, conf)
    needs = (rec != Rec.APPROVE or conf < routing["confidence_threshold"] or risk >= routing["risk_threshold"]
             or bool(flags) or any(r.status != RuleStatus.PASS for r in rules))
    out_bd = breakdown if rec in (Rec.APPROVE, Rec.PARTIAL, Rec.QUERY) else None
    return Evaluation(
        next_state=ClaimState.REVIEWER_QUEUE, owner=Owner.REVIEWER, rule_results=rules, flags=flags,
        decision=Decision(recommendation=rec, confidence=conf, risk_score=risk, needs_reviewer=needs,
                          explanation=_explain(rec, rules, flags, out_bd, claim_type), breakdown=out_bd,
                          if_approved=None if out_bd else breakdown))
