"""Claim state machine + patient/hospital tracker. Pure functions, no database access."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from .schemas import ClaimState as S, Owner

ALLOWED: dict[S, set[S]] = {
    S.SUBMITTED: {S.DOCS_CHECK},
    S.DOCS_CHECK: {S.INCOMPLETE, S.AI_REVIEW},
    S.INCOMPLETE: {S.AWAITING_HOSPITAL},
    S.AI_REVIEW: {S.REVIEWER_QUEUE, S.INCOMPLETE},
    S.REVIEWER_QUEUE: {S.QUERY_RAISED, S.APPROVED, S.REJECTED},
    S.QUERY_RAISED: {S.AWAITING_HOSPITAL},
    S.AWAITING_HOSPITAL: {S.AI_REVIEW},
    S.APPROVED: {S.SETTLEMENT},
    S.SETTLEMENT: set(),
    S.REJECTED: {S.REVIEWER_QUEUE},      # only through claims.appeal: the patient asks for a second look
}

OWNER = {S.SUBMITTED: Owner.TPA_AI, S.DOCS_CHECK: Owner.TPA_AI, S.AI_REVIEW: Owner.TPA_AI,
         S.INCOMPLETE: Owner.HOSPITAL, S.AWAITING_HOSPITAL: Owner.HOSPITAL, S.QUERY_RAISED: Owner.HOSPITAL,
         S.REVIEWER_QUEUE: Owner.REVIEWER, S.APPROVED: Owner.INSURER, S.SETTLEMENT: Owner.INSURER,
         S.REJECTED: Owner.PATIENT}

SLA_HOURS = {S.SUBMITTED: 1, S.DOCS_CHECK: 1, S.AI_REVIEW: 1, S.INCOMPLETE: 72, S.AWAITING_HOSPITAL: 72,
             S.QUERY_RAISED: 72, S.REVIEWER_QUEUE: 24, S.APPROVED: 48}

# The AI review is an automatic step that takes seconds, so it is not shown as a stage of its own: while it runs the
# claim is still in "Documents check".
STAGES = [("Submitted", {S.SUBMITTED}),
          ("Documents check", {S.DOCS_CHECK, S.INCOMPLETE, S.AWAITING_HOSPITAL, S.AI_REVIEW}),
          ("Reviewer", {S.REVIEWER_QUEUE, S.QUERY_RAISED}),
          ("Decision", {S.APPROVED, S.REJECTED}), ("Settlement", {S.SETTLEMENT})]
# A pre-authorization ends when the cashless limit is issued: there is no settlement stage.
PRE_STAGES = STAGES[:3] + [("Authorization decision", {S.APPROVED, S.REJECTED, S.SETTLEMENT})]

TERMINAL = {S.SETTLEMENT, S.REJECTED}
PRE_TERMINAL = {S.APPROVED, S.SETTLEMENT, S.REJECTED}


def terminal_states(kind: str) -> set:
    return TERMINAL if kind != "preauth" else PRE_TERMINAL


class IllegalTransition(ValueError):
    pass


def check_transition(cur: S, new: S) -> None:
    if new not in ALLOWED[cur]:
        raise IllegalTransition(f"{cur.value} -> {new.value} is not allowed")


def aware(dt: Optional[datetime]) -> Optional[datetime]:
    """SQLite hands datetimes back naive; they are always UTC."""
    return dt.replace(tzinfo=timezone.utc) if dt and dt.tzinfo is None else dt


def irdai_hours(kind: str) -> int:
    """Hours the insurer has to answer a pre-authorization or a discharge request."""
    from .engine.refdata import load
    return load().rules["irdai_hours"]["preauth" if kind == "preauth" else "discharge"]


def sla_due(state: S, now: datetime, kind: str = "discharge", received: Optional[datetime] = None) -> Optional[datetime]:
    """When this step is due. The reviewer's limit is the IRDAI one, counted from when the hospital last sent something
    (`received`); without it (an appeal, which that limit does not cover) the reviewer has SLA_HOURS."""
    if state == S.REVIEWER_QUEUE and received:
        return aware(received) + timedelta(hours=irdai_hours(kind))
    h = SLA_HOURS.get(state)
    return now + timedelta(hours=h) if h else None


def pending_action(state: S, missing: list[str], query_text: str = "", kind: str = "discharge") -> str:
    names = ", ".join(m.replace("_", " ") for m in missing)
    approved = ("Pre-authorization approved. Raise the discharge claim after treatment."
                if kind == "preauth" else "Approved; settlement being prepared")
    return {
        S.SUBMITTED: "Waiting to be checked", S.DOCS_CHECK: "Checking documents",
        S.INCOMPLETE: f"Hospital to upload: {names}" if names else "Hospital to upload missing documents",
        S.AWAITING_HOSPITAL: (f"Hospital to upload: {names}" if names else
                              f"Hospital to answer query: {query_text}" if query_text else "Hospital to respond"),
        S.QUERY_RAISED: f"Hospital to answer query: {query_text}" if query_text else "Hospital to respond",
        S.AI_REVIEW: "AI review in progress", S.REVIEWER_QUEUE: "Waiting for a reviewer to decide",
        S.APPROVED: approved, S.SETTLEMENT: "Settled",
        S.REJECTED: "Rejected; patient may appeal" if kind != "preauth" else "Pre-authorization rejected; patient may appeal",
    }[state]


def delay_reason(state: S, due: Optional[datetime], pending: str, now: datetime, kind: str = "discharge") -> str:
    due = aware(due)
    if state in terminal_states(kind) or not due or now <= due:
        return ""
    late = now - due
    if late < timedelta(days=1):
        return f"Overdue by {max(1, round(late.total_seconds() / 3600))} hour(s) while: {pending}"
    return f"Overdue by {late.days} day(s) while: {pending}"


def tracker(state: S, due: Optional[datetime], missing: list[str], query_text: str, now: Optional[datetime] = None,
            kind: str = "discharge") -> dict:
    now = now or datetime.now(timezone.utc)
    stages, terminal = (PRE_STAGES if kind == "preauth" else STAGES), terminal_states(kind)
    cur = next(i for i, (_, ss) in enumerate(stages) if state in ss)
    pending = pending_action(state, missing, query_text, kind)
    return {
        "state": state.value, "owner": OWNER[state].value, "pending_action": pending, "kind": kind,
        "sla_due_at": aware(due).isoformat() if due else None,
        "delay_reason": delay_reason(state, due, pending, now, kind),
        "stages": [{"label": lbl, "status": "rejected" if state == S.REJECTED and i == cur else
                    "done" if i < cur or state in terminal and i == cur and state != S.REJECTED else
                    "current" if i == cur else "todo"} for i, (lbl, _) in enumerate(stages)],
    }