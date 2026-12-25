"""The notification bell in each portal: the latest changes that matter to the person signed in, read from the audit trail."""
from datetime import datetime, timezone

from sqlmodel import Session, select

from .models import AuditEvent, ClaimRow
from .schemas import ClaimState as S
from .tracker import aware

# which new states each portal hears about (its own actions are left out)
WATCH = {
    "insurer": {S.REVIEWER_QUEUE},
    "hospital": {S.AWAITING_HOSPITAL, S.APPROVED, S.REJECTED, S.SETTLEMENT},
    "patient": {S.DOCS_CHECK, S.AWAITING_HOSPITAL, S.REVIEWER_QUEUE, S.APPROVED, S.REJECTED, S.SETTLEMENT},
}
LIMIT = 20


def feed(s: Session, role: str, scope) -> list[dict]:
    """Newest first. `scope` is the database condition that keeps the list to this account's own claims."""
    states = [x.value for x in WATCH[role]]
    q = (select(AuditEvent, ClaimRow.patient, ClaimRow.claim_type).join(ClaimRow, ClaimRow.id == AuditEvent.claim_id)
         .where(scope, AuditEvent.action == "state_change", AuditEvent.after.in_(states)).order_by(AuditEvent.id.desc()).limit(LIMIT))
    out = [dict(id=str(e.id), claim_id=e.claim_id, patient=patient, claim_type=kind, ts=aware(e.ts).isoformat(),
                code="APPEAL" if e.actor == "patient" else e.after) for e, patient, kind in s.exec(q)]
    if role == "insurer":        # and the claims whose time limit has passed without an answer
        now = datetime.now(timezone.utc)
        late = s.exec(select(ClaimRow.id, ClaimRow.patient, ClaimRow.claim_type, ClaimRow.sla_due_at)
                      .where(scope, ClaimRow.state == S.REVIEWER_QUEUE.value, ClaimRow.sla_due_at != None))   # noqa: E711
        out += [dict(id=f"late-{i}", claim_id=i, patient=p, claim_type=k, ts=aware(due).isoformat(), code="LATE")
                for i, p, k, due in late if aware(due) < now]
    return sorted(out, key=lambda x: x["ts"], reverse=True)[:LIMIT]
