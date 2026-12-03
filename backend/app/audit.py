"""Audit trail. Every state change and every reviewer decision writes an AuditEvent."""
from datetime import datetime, timezone

from sqlmodel import Session, select

from .models import AuditEvent, ClaimRow
from .schemas import ClaimState
from .tracker import OWNER, check_transition, sla_due


def record(s: Session, claim_id: int, actor: str, action: str, before: str = "", after: str = "",
           reason: str = "") -> AuditEvent:
    ev = AuditEvent(claim_id=claim_id, actor=actor, action=action, before=before, after=after, reason=reason)
    s.add(ev)
    return ev


def transition(s: Session, row: ClaimRow, new: ClaimState, actor: str, reason: str = "") -> None:
    """The only way a claim's state changes. Raises IllegalTransition for moves the state machine forbids."""
    cur = ClaimState(row.state)
    check_transition(cur, new)
    now = datetime.now(timezone.utc)
    record(s, row.id, actor, "state_change", cur.value, new.value, reason)
    row.state, row.owner, row.sla_due_at, row.updated_at = new.value, OWNER[new].value, sla_due(new, now), now
    s.add(row)
    from . import notify      # imported here: notify itself uses this module
    notify.note(s, row.id, new)


def trail(s: Session, claim_id: int) -> list[AuditEvent]:
    return list(s.exec(select(AuditEvent).where(AuditEvent.claim_id == claim_id).order_by(AuditEvent.id)))
