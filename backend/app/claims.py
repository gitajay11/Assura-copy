"""Claim lifecycle service: ingest -> extract -> evaluate -> reviewer decision. Every change is audited."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import func
from sqlmodel import Session, delete, select

from . import audit
from .config import settings
from .engine.aggregate import evaluate
from .engine.refdata import load
from .extract.pipeline import process_packet
from . import models
from .fmt import rs
from .models import AppealFile, AuditEvent, ClaimRow, Document, FlagRow, Message, RuleResultRow, StoredFile
from .schemas import ClaimState as S, ClaimType, Evaluation, Recommendation as Rec
from .tracker import aware, pending_action, tracker

ALLOWED_EXT = {".pdf", ".jpg", ".jpeg", ".png"}
# which reviewer action agrees with which AI recommendation (anything else is an override and needs a reason)
AGREES = {"approve": {Rec.APPROVE, Rec.PARTIAL, Rec.AUTO_READY}, "reject": {Rec.REJECT, Rec.REIMBURSEMENT},
          "query": {Rec.QUERY}}


class BadRequest(ValueError):
    pass


MAX_FILES, MAX_FILE_BYTES, MAX_UPLOAD_BYTES = 20, 10 * 1024 * 1024, 30 * 1024 * 1024


def check_files(files: dict[str, bytes]) -> None:
    """Refuse a bad upload before anything is written, so a rejected upload never leaves a half-made claim behind."""
    if not files:
        raise BadRequest("Upload at least one document")
    if len(files) > MAX_FILES:
        raise BadRequest(f"Too many files (maximum {MAX_FILES})")
    for name, data in files.items():
        if Path(name).suffix.lower() not in ALLOWED_EXT:
            raise BadRequest(f"Unsupported file type: {Path(name).name} (use PDF, JPG or PNG)")
        if len(data) > MAX_FILE_BYTES:
            raise BadRequest(f"{Path(name).name} is too large (maximum {MAX_FILE_BYTES // (1024 * 1024)} MB per file)")
    if sum(map(len, files.values())) > MAX_UPLOAD_BYTES:
        raise BadRequest(f"The files are too large together (maximum {MAX_UPLOAD_BYTES // (1024 * 1024)} MB)")


def claim_dir(claim_id: int) -> Path:
    """The claim's working folder. Files that are in the database but missing on disk (after a restart on a host with a
    temporary disk) are written back first, so every reader sees the full set."""
    d = Path(settings.uploads_dir) / str(claim_id)
    try:
        with Session(models.engine) as s:
            have = {p.name for p in d.iterdir()} if d.exists() else set()
            missing = [n for n in s.exec(select(StoredFile.name).where(StoredFile.claim_id == claim_id)) if n not in have]
            for n in missing:
                row = s.exec(select(StoredFile).where(StoredFile.claim_id == claim_id, StoredFile.name == n)).first()
                d.mkdir(parents=True, exist_ok=True)
                (d / n).write_bytes(row.data)
    except Exception:       # the folder still works for files that are there; never fail a request over a restore
        pass
    return d


def _load(row: ClaimRow) -> dict:
    return json.loads(row.decision_json or "{}")


def _save_files(s: Session, claim_id: int, files: dict[str, bytes]) -> list[str]:
    """Write the uploads to the working folder and keep a copy in the database (the caller commits)."""
    check_files(files)
    d = claim_dir(claim_id)
    d.mkdir(parents=True, exist_ok=True)
    saved = []
    for name, data in files.items():
        name = Path(name).name
        (d / name).write_bytes(data)
        s.exec(delete(StoredFile).where(StoredFile.claim_id == claim_id, StoredFile.name == name))   # a re-upload replaces the old file
        s.add(StoredFile(claim_id=claim_id, name=name, data=data))
        saved.append(name)
    return saved


def create_claim(s: Session, files: dict[str, bytes], claim_type: ClaimType = ClaimType.DISCHARGE,
                 actor: str = "hospital", submitted_by: str = "", provider: str = "",
                 declared_policy_no: str = "") -> ClaimRow:
    check_files(files)
    if submitted_by:
        actor = f"hospital:{submitted_by}"
    row = ClaimRow(claim_type=claim_type.value, submitted_by=submitted_by, provider=provider,
                   declared_policy_no=declared_policy_no, state=S.SUBMITTED.value, owner="TPA-AI",
                   pending_action=pending_action(S.SUBMITTED, []))
    s.add(row)
    s.commit()
    s.refresh(row)
    names = _save_files(s, row.id, files)
    audit.record(s, row.id, actor, "claim_submitted", after=", ".join(names),
                 reason=f"provider {provider}, policy {declared_policy_no}" if provider else "")
    from . import notify
    notify.note(s, row.id, S.SUBMITTED)      # the patient hears about it as soon as it is created
    s.commit()
    return row


def add_documents(s: Session, row: ClaimRow, files: dict[str, bytes], actor: str = "hospital") -> None:
    if S(row.state) != S.AWAITING_HOSPITAL:
        raise BadRequest(f"Claim is {row.state}; documents can only be added while it awaits the hospital")
    names = _save_files(s, row.id, files)
    audit.record(s, row.id, actor, "documents_added", after=", ".join(names))
    s.commit()


def _prior_claims(s: Session, row: ClaimRow, policy_no: Optional[str]) -> list[dict]:
    out = []
    # a pre-authorization and the later discharge claim for the same admission are not duplicates of each other
    # every policy, not just this one: the same stay can be sent again under the patient's other policy
    for o in s.exec(select(ClaimRow).where(ClaimRow.id < row.id, ClaimRow.claim_type == row.claim_type,
                                           ClaimRow.state != S.REJECTED.value)):
        c = json.loads(o.claim_json)
        out.append(dict(claim_id=o.id, policy_no=o.policy_no, admission_date=c.get("admission_date"),
                        hospital=o.hospital, patient_name=c.get("patient_name"), patient_dob=c.get("patient_dob")))
    return out


def approved_elsewhere(s: Session, policy_no: Optional[str], claim_id: int) -> float:
    """Money already approved on this policy by OTHER claims. A pre-authorization limit is not money spent."""
    if not policy_no:
        return 0
    rows = s.exec(select(ClaimRow).where(OWNER == policy_no, ClaimRow.id != claim_id, ClaimRow.claim_type != "preauth"))
    return sum((_decided_breakdown(r) or {}).get("payable", 0) for r in rows)


def _fit_to_cover(s: Session, row: ClaimRow, dec: dict, bd: dict) -> Optional[float]:
    """Another claim may have been approved since this one was evaluated. If the amount no longer fits the remaining
    cover, lower it (clause 7.2) and return the new amount, else None."""
    policy_no = owner_policy(row)
    pol = load().policies.get(policy_no)
    if not pol:
        return None
    left = max(0, pol["sum_insured"] - pol.get("si_utilized", 0) - approved_elsewhere(s, policy_no, row.id))
    excess = bd["payable"] - left
    if excess <= 0:
        return None
    bd["disallowed"].append(dict(item="Sum insured exhausted", amount=excess, clause_id="7.2", reason="sum insured balance"))
    bd["payable"], bd["patient_owes"] = left, bd["patient_owes"] + excess
    row.decision_json = json.dumps(dec)
    s.add(row)
    return left


def _persist(s: Session, row: ClaimRow, pe, ev: Evaluation) -> None:
    c = pe.claim
    row.patient, row.policy_no, row.hospital = c.patient_name or "", c.policy_no or "", c.hospital or ""
    pol = load().policies.get(row.policy_no)
    if pol:
        row.provider = pol["provider"]   # the policy master is authoritative for who insures the member
    row.claim_json = c.model_dump_json()
    d = ev.decision
    row.recommendation, row.confidence, row.risk_score = d.recommendation.value, d.confidence, d.risk_score
    appeal = _load(row).get("appeal")            # a fresh evaluation supersedes any old query/final, but never the appeal
    row.decision_json = json.dumps({**ev.model_dump(mode="json"), **({"appeal": appeal} if appeal else {})})
    for tbl in (Document, RuleResultRow, FlagRow):
        s.exec(delete(tbl).where(tbl.claim_id == row.id))
    for dt, de in pe.docs.items():
        s.add(Document(claim_id=row.id, type=dt, file_path=de.source_file, extracted_json=de.model_dump_json()))
    for r in ev.rule_results:
        s.add(RuleResultRow(claim_id=row.id, **r.model_dump(mode="json")))
    for f in ev.flags:
        s.add(FlagRow(claim_id=row.id, **f.model_dump(mode="json")))


def _message(s: Session, row: ClaimRow, audience: str, text: str) -> None:
    s.add(Message(claim_id=row.id, audience=audience, text=text))


def process(s: Session, row: ClaimRow) -> Evaluation:
    """Run extraction + engines and move the claim along the state machine."""
    cur = S(row.state)
    if cur == S.SUBMITTED:
        audit.transition(s, row, S.DOCS_CHECK, "AI", "documents received")
    elif cur == S.AWAITING_HOSPITAL:
        audit.transition(s, row, S.AI_REVIEW, "AI", "hospital resubmitted")
    elif cur not in (S.DOCS_CHECK, S.AI_REVIEW):
        raise BadRequest(f"Claim in {row.state} cannot be processed")
    s.commit()

    pe = process_packet(claim_dir(row.id))   # may raise LLMUnavailable; claim stays where it is, retry via /process
    ev = evaluate(pe, ClaimType(row.claim_type), _prior_claims(s, row, pe.claim.policy_no),
                  declared_policy_no=row.declared_policy_no or None,
                  approved_elsewhere=approved_elsewhere(s, pe.claim.policy_no, row.id))
    _persist(s, row, pe, ev)
    d = ev.decision
    audit.record(s, row.id, "AI", "ai_recommendation", after=d.recommendation.value,
                 reason=f"confidence {d.confidence:.2f}, risk {d.risk_score:.2f}. {d.explanation}")
    if ev.missing_docs:
        audit.transition(s, row, S.INCOMPLETE, "AI", f"missing: {', '.join(ev.missing_docs)}")
        audit.transition(s, row, S.AWAITING_HOSPITAL, "AI", "hospital notified")
        names = ", ".join(m.replace("_", " ") for m in ev.missing_docs)
        bad = " ".join(f.message for f in ev.flags if f.kind.value == "UNREADABLE")
        _message(s, row, "hospital", f"Claim {row.id} is incomplete. Please upload: {names}. {bad}".strip())
    else:
        if S(row.state) == S.DOCS_CHECK:
            audit.transition(s, row, S.AI_REVIEW, "AI", "documents complete")
        audit.transition(s, row, S.REVIEWER_QUEUE, "AI", "ready for reviewer")
    row.pending_action = _appeal_action(row) or pending_action(S(row.state), ev.missing_docs, "", row.claim_type)
    s.add(row)
    s.commit()
    return ev


# ------------------------------------------------------------------ appeals
MIN_APPEAL, MAX_APPEAL, MAX_APPEAL_FILES = 20, 2000, 5


def open_appeal(row: ClaimRow) -> Optional[dict]:
    """The appeal still waiting for a decision, or None."""
    a = _load(row).get("appeal")
    return a if a and not a.get("outcome") else None


def _appeal_action(row: ClaimRow) -> str:
    """The "what is happening now" line while an appeal is with the reviewer, and after it was turned down."""
    a = _load(row).get("appeal")
    if a and not a.get("outcome") and row.state == S.REVIEWER_QUEUE.value:
        return "Appeal: waiting for a different reviewer to decide"
    if a and a.get("outcome") == "rejected" and row.state == S.REJECTED.value:
        return "Appeal not accepted; patient may go to the Insurance Ombudsman"
    return ""


def appeal_view(row: ClaimRow) -> Optional[dict]:
    """What the patient sees about appealing: whether and until when they can, or how their appeal is going. Reviewer names
    are internal and left out. None when the claim was never rejected."""
    a = _load(row).get("appeal")
    if a:
        return dict(can_appeal=False, status=a.get("outcome") or "open", reason=a["reason"], files=a["files"],
                    raised_at=a["raised_at"], decided_at=a.get("decided_at"))
    if row.state != S.REJECTED.value:
        return None
    until = aware(row.updated_at) + timedelta(days=load().rules["appeal"]["window_days"])   # a rejected row was last touched by the rejection
    return dict(can_appeal=datetime.now(timezone.utc) <= until, status=None, until=until.isoformat())


def appeal(s: Session, row: ClaimRow, reason: str, files: Optional[dict[str, bytes]] = None) -> None:
    """The patient asks for a rejected claim to be looked at again. It goes back to the reviewer queue, where a different
    reviewer decides. Nothing is re-extracted: the rules' findings stand, and the appeal is new evidence for the human."""
    reason, files = (reason or "").strip(), files or {}
    info = appeal_view(row)
    if not info:
        raise BadRequest("Only a rejected claim can be appealed")
    if info["status"]:
        raise BadRequest("This claim has already been appealed. A claim can be appealed once.")
    if not info["can_appeal"]:
        raise BadRequest(f"The time to appeal is over (within {load().rules['appeal']['window_days']} days of the decision)")
    if len(reason) < MIN_APPEAL:
        raise BadRequest(f"Tell us why you think the decision is wrong (at least {MIN_APPEAL} characters)")
    if len(reason) > MAX_APPEAL:
        raise BadRequest(f"Please keep your reason under {MAX_APPEAL} characters")
    if files:
        if len(files) > MAX_APPEAL_FILES:
            raise BadRequest(f"Too many files (maximum {MAX_APPEAL_FILES})")
        check_files(files)
    newer = _newer_claim(s, row)
    if newer:
        raise BadRequest(f"The hospital has already sent this treatment again as claim {newer}. Follow that claim instead.")
    dec = _load(row)
    first = dec.pop("final", None) or {}
    names = []
    for name, data in files.items():
        s.add(AppealFile(claim_id=row.id, name=Path(name).name, data=data))
        names.append(Path(name).name)
    dec["appeal"] = dict(reason=reason, files=names, raised_at=datetime.now(timezone.utc).isoformat(), outcome=None,
                         first_decision=dict(reviewer=first.get("reviewer", ""), note=first.get("patient_note", ""),
                                             at=aware(row.updated_at).isoformat()))
    row.decision_json = json.dumps(dec)
    audit.record(s, row.id, "patient", "appeal_raised", after=", ".join(names), reason=reason)
    audit.transition(s, row, S.REVIEWER_QUEUE, "patient", "appeal against the rejection")
    row.pending_action = _appeal_action(row)
    s.add(row)
    s.commit()


def _newer_claim(s: Session, row: ClaimRow) -> Optional[int]:
    """A later claim for the same stay that is not rejected: reopening this one too could pay the same treatment twice."""
    c = json.loads(row.claim_json or "{}")
    for o in s.exec(select(ClaimRow).where(ClaimRow.id > row.id, OWNER == owner_policy(row), ClaimRow.claim_type == row.claim_type,
                                           ClaimRow.state != S.REJECTED.value)):
        if o.hospital == row.hospital and json.loads(o.claim_json or "{}").get("admission_date") == c.get("admission_date"):
            return o.id
    return None


def appeal_file(s: Session, row: ClaimRow, name: str) -> Optional[bytes]:
    f = s.exec(select(AppealFile).where(AppealFile.claim_id == row.id, AppealFile.name == name)).first()
    return f.data if f else None


def _person(reviewer: str) -> str:
    """'  Asha  Rao (login@x)' -> 'asha rao': the name as typed, without the shared account it was typed under."""
    return " ".join(reviewer.rsplit(" (", 1)[0].split()).casefold()


def _check_appeal_decision(ap: dict, action: str, reviewer: str, patient_note: str) -> None:
    first = (ap.get("first_decision") or {}).get("reviewer", "")
    if first and _person(first) == _person(reviewer or "unknown"):
        raise BadRequest(f"{first.rsplit(' (', 1)[0]} rejected this claim, so a different reviewer must decide the appeal. "
                         "Enter the name of the reviewer who is deciding.")
    if action == "reject" and not patient_note:
        raise BadRequest("Write an explanation for the patient: they must be told why the appeal was not accepted")


MAX_PATIENT_NOTE = 1000


def decide(s: Session, row: ClaimRow, action: str, reviewer: str, reason: str = "", query_text: str = "",
           patient_note: str = "", confirm_high_risk: bool = False) -> None:
    """Human finalizes. Overriding the AI recommendation requires a written reason (internal, audit only).
    `patient_note` is a separate, optional explanation written for the patient; on a rejection it is shown in
    their portal next to the rule-based summary."""
    if S(row.state) != S.REVIEWER_QUEUE:
        raise BadRequest(f"Claim is {row.state}; only claims in REVIEWER_QUEUE can be decided")
    if action not in AGREES:
        raise BadRequest("action must be approve, reject or query")
    if action == "query" and not query_text.strip():
        raise BadRequest("query_text is required when raising a query")
    patient_note = (patient_note or "").strip() if action == "reject" else ""
    if len(patient_note) > MAX_PATIENT_NOTE:
        raise BadRequest(f"The note for the patient is too long (maximum {MAX_PATIENT_NOTE} characters)")
    ap = open_appeal(row)
    if ap:
        _check_appeal_decision(ap, action, reviewer, patient_note)
    ai = Rec(row.recommendation)
    actor = f"reviewer:{reviewer or 'unknown'}"
    risky = action == "approve" and high_risk(row)
    if risky and not confirm_high_risk:      # second check, enforced on the server as well as in the screen
        raise BadRequest(f"The risk score is high ({row.risk_score:.0%}, above "
                         f"{load().rules['routing']['high_risk_confirm']:.0%}). Confirm that you want to approve it anyway.")
    if ai not in AGREES[action]:
        if not reason.strip():
            raise BadRequest(f"AI recommended {ai.value}; a reason is required to {action} instead")
        audit.record(s, row.id, actor, "override", ai.value, action, reason)
    if risky:
        audit.record(s, row.id, actor, "high_risk_confirmed", after=f"{row.risk_score:.0%}",
                     reason="reviewer confirmed approval of a claim above the high-risk threshold")
    dec = _load(row)
    new = {"approve": S.APPROVED, "reject": S.REJECTED, "query": S.QUERY_RAISED}[action]
    bd = (dec.get("decision") or {}).get("breakdown")
    if action == "approve" and not bd:
        # the AI recommended rejecting, so no payable was published; the reviewer overrode it, so use the rule-computed amounts
        bd = (dec.get("decision") or {}).get("if_approved")
        if bd:
            dec["decision"]["breakdown"] = bd
    if action == "approve" and bd and (left := _fit_to_cover(s, row, dec, bd)) is not None:
        audit.record(s, row.id, "system", "cover_recalculated", after=f"{left:.0f}",
                     reason="another claim on this policy used part of the sum insured")
        s.commit()          # keep the corrected amount; the reviewer must look at it and approve again
        raise BadRequest(f"Another approved claim has used part of this policy's cover: the payable amount is now "
                         f"{rs(left)}. Check the new amount and approve again.")
    if action == "approve":
        dec["final"] = {"action": action, "reviewer": reviewer, "payable": bd["payable"] if bd else None}
    else:
        dec["final"] = {"action": action, "reviewer": reviewer, "payable": 0}
        if patient_note:
            dec["final"]["patient_note"] = patient_note
            audit.record(s, row.id, actor, "note_for_patient", after=patient_note, reason="shown in the patient portal")
    if ap and action != "query":       # a query only pauses the appeal; it comes back to the reviewer afterwards
        outcome = "approved" if action == "approve" else "rejected"
        dec["appeal"].update(outcome=outcome, decided_at=datetime.now(timezone.utc).isoformat(), reviewer=reviewer)
        audit.record(s, row.id, actor, "appeal_decided", "open", outcome, reason or patient_note)
    if action == "query":
        dec["query_text"] = query_text.strip()
        _message(s, row, "hospital", f"Query on claim {row.id}: {query_text.strip()}")
    row.decision_json = json.dumps(dec)
    audit.transition(s, row, new, actor, reason or action)
    if action == "query":
        audit.transition(s, row, S.AWAITING_HOSPITAL, "system", "query sent to hospital")
    row.pending_action = _appeal_action(row) or pending_action(S(row.state), [], dec.get("query_text", ""), row.claim_type)
    if row.claim_type == "preauth" and S(row.state) == S.APPROVED:
        limit = (dec["final"].get("payable") or 0)
        row.pending_action = (f"Pre-authorization approved: cashless limit {limit:,.0f} rupees. "
                              f"Raise the discharge claim after treatment.")
    s.add(row)
    s.commit()


def settle(s: Session, row: ClaimRow, actor: str = "insurer") -> None:
    if row.claim_type == "preauth":
        raise BadRequest("A pre-authorization is not settled; the hospital raises a discharge claim after treatment")
    if S(row.state) != S.APPROVED:
        raise BadRequest(f"Claim is {row.state}; only APPROVED claims can be settled")
    audit.transition(s, row, S.SETTLEMENT, actor, "payment released")
    row.pending_action = pending_action(S.SETTLEMENT, [])
    s.add(row)
    s.commit()


def verify_policy(provider: str, policy_no: str) -> dict:
    """Entry-time check for the hospital's new-claim form. Returns the policy record or raises BadRequest."""
    ref = load()
    if provider not in ref.providers:
        raise BadRequest("Select an insurance provider")
    no = (policy_no or "").strip().upper()
    if not no:
        raise BadRequest("Enter the policy number")
    pol = ref.policies.get(no)
    if not pol:
        raise BadRequest(f"No policy {no} was found. Check the number and try again.")
    if pol["provider"] != provider:
        raise BadRequest(f"Policy {no} is not issued by {ref.providers[provider]['name']} - "
                         f"select the correct insurance provider.")
    return pol


def provider_info(provider_id: str) -> dict:
    p = load().providers.get(provider_id)
    return dict(provider=provider_id, provider_name=p["name"] if p else "", provider_short=p["short"] if p else "")


def owner_policy(row: ClaimRow) -> str:
    """The policy a claim belongs to for the patient: the one the hospital declared when raising it (checked against
    the policy master at entry), else the one read from the documents. Documents that name somebody else's policy are
    flagged as a mismatch; they must never move the claim into another patient's portal or inbox."""
    return row.declared_policy_no or row.policy_no


# the same rule as owner_policy, for database queries
OWNER = func.coalesce(func.nullif(ClaimRow.declared_policy_no, ""), ClaimRow.policy_no)


def high_risk(row: ClaimRow) -> bool:
    """Risk above the rule-pack threshold: approving then needs an explicit second confirmation."""
    return (row.risk_score or 0) > load().rules["routing"]["high_risk_confirm"]


def summary(row: ClaimRow) -> dict:
    c = json.loads(row.claim_json or "{}")
    return dict(**provider_info(row.provider), submitted_by=row.submitted_by,
                high_risk=high_risk(row), submitted_at=row.created_at.isoformat(), admission_date=c.get("admission_date"),
                procedure=c.get("procedure"), billed=c.get("bill_total"), estimated_cost=c.get("estimated_cost"),
                id=row.id, patient=row.patient, policy_no=row.policy_no, hospital=row.hospital,
                state=row.state, owner=row.owner, pending_action=row.pending_action,
                recommendation=row.recommendation, confidence=row.confidence, risk_score=row.risk_score,
                claim_type=row.claim_type, updated_at=row.updated_at.isoformat(), appeal=_appeal_status(row),
                sla_due_at=aware(row.sla_due_at).isoformat() if row.sla_due_at else None)


def _appeal_status(row: ClaimRow) -> Optional[str]:
    """open | approved | rejected, or None when the claim was never appealed."""
    return (appeal_view(row) or {}).get("status")


def track(row: ClaimRow) -> dict:
    dec = _load(row)
    return tracker(S(row.state), row.sla_due_at, dec.get("missing_docs", []), dec.get("query_text", ""),
                   kind=row.claim_type)


def _decided_breakdown(row: ClaimRow) -> Optional[dict]:
    """Amounts are only shown to hospital / patient once the reviewer has approved."""
    if row.state not in (S.APPROVED.value, S.SETTLEMENT.value):
        return None
    return (_load(row).get("decision") or {}).get("breakdown")


def hospital_views(s: Session, rows: list[ClaimRow]) -> list[dict]:
    """hospital_view for a whole list. Documents, messages and history are read once for all the claims, not once per claim:
    every query to a remote database costs a visible part of a second."""
    ids = [r.id for r in rows]
    docs, msgs, moves = ({i: [] for i in ids} for _ in range(3))
    if ids:
        for d in s.exec(select(Document.claim_id, Document.id, Document.type, Document.file_path)
                        .where(Document.claim_id.in_(ids)).order_by(Document.id)):
            docs[d.claim_id].append(dict(id=d.id, type=d.type, file=d.file_path))
        for m in s.exec(select(Message.claim_id, Message.text, Message.created_at)
                        .where(Message.claim_id.in_(ids), Message.audience == "hospital").order_by(Message.id)):
            msgs[m.claim_id].append(dict(text=m.text, created_at=m.created_at.isoformat()))
        for a in s.exec(select(AuditEvent.claim_id, AuditEvent.ts, AuditEvent.after)
                        .where(AuditEvent.claim_id.in_(ids), AuditEvent.action == "state_change").order_by(AuditEvent.id)):
            moves[a.claim_id].append(dict(ts=a.ts.isoformat(), state=a.after))
    return [_hospital_view(r, docs[r.id], msgs[r.id], moves[r.id]) for r in rows]


def hospital_view(s: Session, row: ClaimRow) -> dict:
    return hospital_views(s, [row])[0]


def _hospital_view(row: ClaimRow, documents: list[dict], messages: list[dict], history: list[dict]) -> dict:
    """What a hospital may see: status, what it owes, its messages and (once approved) the payment split.
    No AI scores, rule internals or reviewer notes."""
    dec, rejection = _load(row), rejection_summary(row)
    c = json.loads(row.claim_json or "{}")
    return dict(
        **provider_info(row.provider), declared_policy_no=row.declared_policy_no, claim_type=row.claim_type,
        id=row.id, patient=row.patient, policy_no=row.policy_no, hospital=row.hospital, state=row.state,
        owner=row.owner, pending_action=row.pending_action, updated_at=row.updated_at.isoformat(),
        submitted_at=row.created_at.isoformat(), admission_date=c.get("admission_date"),
        discharge_date=c.get("discharge_date"), diagnosis=c.get("diagnosis"), procedure=c.get("procedure"),
        billed=c.get("bill_total"), estimated_cost=c.get("estimated_cost"),
        action_required=S(row.state) in (S.AWAITING_HOSPITAL, S.INCOMPLETE, S.QUERY_RAISED),
        missing_docs=dec.get("missing_docs", []), query_text=dec.get("query_text", ""),
        documents=documents, messages=messages, history=history,
        tracker=track(row), breakdown=_decided_breakdown(row), appeal=_appeal_status(row),
        rejection=rejection, rejection_headline=((rejection or {}).get("reasons") or [{}])[0].get("title"))


def patient_view(row: ClaimRow) -> dict:
    """What a patient may see. Minimal: no documents, rules, scores or audit."""
    return dict(id=row.id, patient=row.patient, hospital=row.hospital, state=row.state, owner=row.owner,
                pending_action=row.pending_action, tracker=track(row), breakdown=_decided_breakdown(row))


def bucket(state: str, kind: str = "discharge") -> str:
    """Patient-facing grouping: Completed = paid out (or, for a pre-authorization, approved), Rejected,
    everything else is still Active."""
    done = {S.SETTLEMENT.value} | ({S.APPROVED.value} if kind == "preauth" else set())
    return "completed" if state in done else "rejected" if state == S.REJECTED.value else "active"


def estimate(row: ClaimRow) -> Optional[dict]:
    """What the AI's calculation says the claim will probably pay, shown to the patient BEFORE the reviewer decides.
    Clearly an estimate: only when the engines produced a payable breakdown and the AI did not recommend rejection."""
    if row.state in (S.APPROVED.value, S.SETTLEMENT.value, S.REJECTED.value):
        return None
    d = (_load(row).get("decision") or {})
    bd = d.get("breakdown")
    if not bd or d.get("recommendation") in ("REJECT", "REIMBURSEMENT"):
        return None
    return dict(claimed=bd["claimed"], payable=bd["payable"], patient_owes=bd["patient_owes"],
                disallowed=[dict(item=x["item"], amount=x["amount"], reason=x["reason"], clause_id=x["clause_id"])
                            for x in bd["disallowed"]])


def patient_card(row: ClaimRow) -> dict:
    """One claim as the signed-in patient's dashboard shows it. Amounts only once the reviewer has approved."""
    c = json.loads(row.claim_json or "{}")
    bd = _decided_breakdown(row)
    return dict(
        **provider_info(row.provider), id=row.id, policy_no=owner_policy(row), hospital=row.hospital, state=row.state,
        bucket=bucket(row.state, row.claim_type), claim_type=row.claim_type, estimate=estimate(row),
        owner=row.owner, pending_action=row.pending_action, appeal=appeal_view(row),
        admission_date=c.get("admission_date"), discharge_date=c.get("discharge_date"),
        procedure=c.get("procedure"), diagnosis=c.get("diagnosis"), billed=c.get("bill_total"),
        estimated_cost=c.get("estimated_cost"),
        rejection_headline=((rejection_summary(row) or {}).get("reasons") or [{}])[0].get("title"),
        payable=bd["payable"] if bd else None, patient_owes=bd["patient_owes"] if bd else None,
        submitted_at=row.created_at.isoformat(), updated_at=row.updated_at.isoformat(), tracker=track(row))


def patient_claims(s: Session, policy_nos: list[str]) -> list[dict]:
    rows = s.exec(select(ClaimRow).where(OWNER.in_(policy_nos)).order_by(ClaimRow.updated_at.desc()))
    return [patient_card(r) for r in rows]


def patient_policies(s: Session, policy_nos: list[str], today: Optional[str] = None,
                     claim_rows: Optional[list[ClaimRow]] = None) -> list[dict]:
    """The patient's own policies with live validity and how much has been approved against each."""
    from datetime import date
    ref, today = load(), today or date.today().isoformat()
    out = []
    if claim_rows is None:
        claim_rows = list(s.exec(select(ClaimRow).where(OWNER.in_(policy_nos)))) if policy_nos else []
    for no in policy_nos:
        p = ref.policies.get(no)
        if not p:
            continue
        rows = [r for r in claim_rows if owner_policy(r) == no]
        paid = sum((_decided_breakdown(r) or {}).get("payable", 0) for r in rows if r.claim_type != "preauth")   # a pre-auth limit is not money paid
        out.append(dict(
            **provider_info(p["provider"]), policy_no=no, plan=p["plan"], holder_name=p["holder_name"],
            period_start=p["period_start"], period_end=p["period_end"],
            status="Active" if p["period_start"] <= today <= p["period_end"] else "Expired",
            sum_insured=p["sum_insured"], approved_so_far=paid, remaining=p["sum_insured"] - p["si_utilized"] - paid,
            claims=len(rows)))
    return out


def policy_terms(p: dict) -> dict:
    """What a plan covers, for a policy record or a plan being considered (needs `plan` and `sum_insured`): the benefits (in
    rupees and months, from the rule pack for that plan), waiting periods, exclusions, the wording that applies and the
    cashless network. Used for a patient's own policy and for the details shown before buying."""
    ref = load()
    si = p["sum_insured"]
    r = lambda rid: ref.rule(rid, p)
    money = rs
    room = r("R06_ROOM_RENT")
    cop, sub, spec = r("R10_COPAY"), r("R08_SUBLIMIT")["limits"], r("R04_SPECIFIC_WAIT")
    benefits = [
        dict(label="Sum insured", value=money(si), detail="The most the policy pays in the policy year.", clause_id="7.2"),
        dict(label="Room rent", value=f"Up to {money(si * room['room_pct_of_si'] / 100)} per day",
             detail=f"{room['room_pct_of_si']:g}% of the sum insured, including boarding and nursing.", clause_id="5.1"),
        dict(label="ICU", value=f"Up to {money(si * room['icu_pct_of_si'] / 100)} per day",
             detail=f"{room['icu_pct_of_si']:g}% of the sum insured.", clause_id="5.1"),
        dict(label="Cataract surgery", value=f"Up to {money(sub['cataract'])} per eye",
             detail="Includes the intraocular lens. Other procedures have no separate limit.", clause_id="5.3"),
        dict(label="Co-payment", value=(f"{cop['percent']}% from age {cop['age_at_least']}" if cop["percent"] else "None"),
             detail=("You bear this share of every admissible claim." if cop["percent"] else "The insurer pays the full admissible amount, at any age."),
             clause_id="7.1"),
        dict(label="Cashless treatment", value="Network hospitals only",
             detail="At other hospitals the claim is handled as a reimbursement instead.", clause_id="6.1"),
    ]
    waiting = [
        dict(label="Initial waiting period", value=f"{r('R02_INITIAL_WAIT')['days']} days",
             detail="Illness (not accidents) starting in the first days of the policy is not covered.", clause_id="3.1"),
        dict(label="Pre-existing diseases", value=f"{r('R03_PED_WAIT')['months']} months",
             detail="Counted from the policy inception date.", clause_id="3.2"),
        dict(label="Cataract, hernia, hysterectomy, joint replacement", value=f"{spec['months']} months",
             detail="Counted from the policy inception date. Accidents are exempt.", clause_id="3.3"),
    ]
    exclusions = sorted(r("R05_EXCLUSION")["categories"])
    import json as _json
    from app.engine import refdata as _rd
    meta = _json.loads((_rd.APP / "policy" / "clauses.json").read_text(encoding="utf-8"))
    clauses = [dict(section=meta["sections"].get(c["section"], c["section"]), clause_id=c["clause_id"], title=c["title"],
                    text=ref.clause_text(c["clause_id"], p)) for c in meta["clauses"]]
    network = sorted((dict(name=h["name"], address=h["address"]) for h in ref.hospitals.values() if h["network"]),
                     key=lambda h: h["name"])
    return dict(benefits=benefits, waiting_periods=waiting, exclusions=exclusions, clauses=clauses, network=network)


def patient_policy_detail(s: Session, policy_no: str, today: Optional[str] = None) -> Optional[dict]:
    """Everything a patient can look up about one of their policies: schedule, what the plan covers (in rupees and
    months, from the rule pack for that plan), the policy wording that applies to the plan, the cashless network and
    the claims raised on it."""
    ref = load()
    p = ref.policies.get(policy_no)
    if not p:
        return None
    base = next(x for x in patient_policies(s, [policy_no], today))
    terms = policy_terms(p)
    rows = s.exec(select(ClaimRow).where(OWNER == policy_no).order_by(ClaimRow.updated_at.desc()))
    return dict(**base, dob=p["dob"], gender=p["gender"], inception_date=p["inception_date"],
                declared_ped=p.get("declared_ped", []), **terms, claim_list=[patient_card(x) for x in rows])


RULE_TITLE = {   # plain-language headings for the rules that can end a claim (R01-R05, network)
    "R01_POLICY_ACTIVE": "The policy was not active on the admission date",
    "R02_INITIAL_WAIT": "Within the initial waiting period",
    "R03_PED_WAIT": "Pre-existing condition waiting period",
    "R04_SPECIFIC_WAIT": "Waiting period for this treatment",
    "R05_EXCLUSION": "Treatment is not covered by the policy",
    "R09_NETWORK": "Hospital is not in the insurer's cashless network",
}


def rejection_summary(row: ClaimRow) -> Optional[dict]:
    """Why a claim was rejected, in terms a patient can read. Built from the rule results (with the policy clause
    quoted) plus the reviewer's optional note. Never exposes risk scores, confidence or internal reviewer reasons."""
    if row.state != S.REJECTED.value:
        return None
    dec = _load(row)
    reasons = [dict(title=RULE_TITLE[r["rule_id"]], detail=r["evidence"].replace(" Reviewer to confirm the link.", ""),
                    clause_id=r["clause_id"],
                    clause_text=r["clause_text"])
               for r in dec.get("rule_results", []) if r["status"] != "PASS" and r["rule_id"] in RULE_TITLE]
    for f in dec.get("flags", []):
        if f["kind"] == "DUPLICATE" and ("earlier claim" in f["message"] or "another policy" in f["message"]):
            reasons.append(dict(title="Duplicate claim", detail=f["message"], clause_id="8.2",
                                clause_text=load().clause_text("8.2")))
        if f["kind"] == "FUTURE_DATE":
            reasons.append(dict(title=f["message"], clause_id="", clause_text="",
                                detail="A discharge claim can be raised only after the patient has left the hospital."))
    bad = [f["message"] for f in dec.get("flags", []) if f["kind"] == "MISMATCH"]
    if bad:
        reasons.append(dict(title="The documents do not match", clause_id="", clause_text="",
                            detail="The documents sent by the hospital do not agree with each other or with your policy: "
                                   + "; ".join(dict.fromkeys(bad)) + "."))
    return dict(reasons=reasons, reviewer_note=(dec.get("final") or {}).get("patient_note", ""))


def assistant_data(s: Session, policy_nos: list[str]) -> tuple[list[dict], list[dict]]:
    """The patient's claims (with the full rejection reasons) and policies (with plan terms) for the patient assistant."""
    ref = load()
    rows = list(s.exec(select(ClaimRow).where(OWNER.in_(policy_nos)).order_by(ClaimRow.updated_at.desc())))
    pols = [dict(**p, inception_date=ref.policies[p["policy_no"]]["inception_date"], terms=policy_terms(ref.policies[p["policy_no"]]))
            for p in patient_policies(s, policy_nos, claim_rows=rows)]
    return [dict(**patient_card(r), rejection=rejection_summary(r), disallowed=(_decided_breakdown(r) or {}).get("disallowed", [])) for r in rows], pols


def claim_files(s: Session, row: ClaimRow) -> list[dict]:
    """Every file the hospital uploaded for this claim, with its recognised document type."""
    types = {d.file_path: d.type for d in s.exec(select(Document).where(Document.claim_id == row.id))}
    folder, out = claim_dir(row.id), []
    for p in sorted(folder.iterdir() if folder.exists() else [], key=lambda p: p.stat().st_mtime):
        if p.is_file() and p.suffix.lower() in ALLOWED_EXT:
            st = p.stat()
            out.append(dict(name=p.name, type=types.get(p.name, "other"), size=st.st_size,
                            uploaded_at=datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()))
    return out


def patient_portal_view(s: Session, row: ClaimRow) -> dict:
    """Single-claim status for a signed-in patient: the minimal public view plus the dashboard card fields,
    the documents submitted for the claim, and (if rejected) the reasons."""
    return {**patient_card(row), **patient_view(row), "documents": claim_files(s, row),
            "rejection": rejection_summary(row)}


def patient_lookup(s: Session, policy_no: str, dob: str) -> list[dict]:
    """Demo-grade check: the policy number and the holder's date of birth must match the policy master."""
    from .engine.refdata import load
    pol = load().policies.get(policy_no.strip().upper())
    if not pol or pol["dob"] != dob.strip():
        raise LookupError("No claim found for these details")
    rows = s.exec(select(ClaimRow).where(OWNER == pol["policy_no"]).order_by(ClaimRow.id.desc()))
    return [dict(id=r.id, hospital=r.hospital, admission_date=json.loads(r.claim_json).get("admission_date"),
                 state=r.state, pending_action=r.pending_action, updated_at=r.updated_at.isoformat()) for r in rows]


def detail(s: Session, row: ClaimRow) -> dict:
    dec = _load(row)
    return dict(
        **summary(row), claim=json.loads(row.claim_json), evaluation=dec,
        documents=[dict(id=d.id, type=d.type, file=d.file_path, extracted=json.loads(d.extracted_json))
                   for d in s.exec(select(Document).where(Document.claim_id == row.id))],
        rule_results=[r.model_dump() for r in s.exec(select(RuleResultRow).where(RuleResultRow.claim_id == row.id))],
        flags=[f.model_dump() for f in s.exec(select(FlagRow).where(FlagRow.claim_id == row.id))],
        messages=[dict(audience=m.audience, text=m.text, lang=m.lang, created_at=m.created_at.isoformat())
                  for m in s.exec(select(Message).where(Message.claim_id == row.id).order_by(Message.id))],
        tracker=track(row), audit=[dict(ts=a.ts.isoformat(), actor=a.actor, action=a.action, before=a.before,
                                        after=a.after, reason=a.reason) for a in audit.trail(s, row.id)])
