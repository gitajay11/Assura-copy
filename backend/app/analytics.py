"""Numbers for the insurer's analytics page. Read-only: everything is worked out from the claims and their audit trail."""
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Optional

from sqlmodel import Session, select

from .models import AuditEvent, ClaimRow
from .schemas import ClaimState as S
from .tracker import aware, irdai_hours

RECEIVED = {"claim_submitted", "documents_added"}          # the hospital's turn ends, the insurer's clock starts
ANSWERS = {S.APPROVED.value, S.REJECTED.value, S.QUERY_RAISED.value}


def answers(events: list[AuditEvent]) -> list[dict]:
    """Each time a reviewer answered the hospital: when, and how many minutes after the hospital's last upload.
    Appeals are answered to the patient and have no IRDAI cashless limit, so their `minutes` is None."""
    out, received = [], None
    for e in events:
        if e.action in RECEIVED:
            received = aware(e.ts)
        elif e.action == "appeal_raised":
            received = None
        elif e.action == "state_change" and e.after in ANSWERS and e.actor.startswith("reviewer:"):
            ts = aware(e.ts)
            out.append(dict(ts=ts, minutes=(ts - received).total_seconds() / 60 if received else None))
            received = None
    return out


def _pct(part: int, whole: int) -> Optional[int]:
    return round(100 * part / whole) if whole else None


def _time_limits(rows: list[ClaimRow], trail: dict, now: datetime) -> list[dict]:
    out = []
    for kind in ("preauth", "discharge"):
        limit = irdai_hours(kind) * 60
        mins, late_open = [], 0
        for r in (r for r in rows if r.claim_type == kind):
            mins += [a["minutes"] for a in answers(trail[r.id]) if a["minutes"] is not None]
            appeal = json.loads(r.decision_json or "{}").get("appeal")
            late_open += bool(r.state == S.REVIEWER_QUEUE.value and not appeal and r.sla_due_at and aware(r.sla_due_at) < now)
        in_time = sum(m <= limit for m in mins)
        out.append(dict(kind=kind, limit_hours=irdai_hours(kind), answered=len(mins), in_time=in_time, waiting_late=late_open,
                        in_time_pct=_pct(in_time, len(mins) + late_open), median_minutes=round(median(mins)) if mins else None))
    return out


def _weeks(rows: list[ClaimRow], trail: dict, now: datetime, count: int = 8) -> list[dict]:
    """Claims received and answers given in each of the last `count` weeks (Monday to Sunday, Indian time), oldest first."""
    ist = timezone(timedelta(hours=5, minutes=30))
    monday = lambda dt: (dt.astimezone(ist) - timedelta(days=dt.astimezone(ist).weekday())).date()
    got = Counter(monday(aware(r.created_at)) for r in rows)
    done = Counter(monday(a["ts"]) for r in rows for a in answers(trail[r.id]))
    weeks = [monday(now) - timedelta(weeks=i) for i in range(count - 1, -1, -1)]
    return [dict(week=w.isoformat(), received=got[w], answered=done[w]) for w in weeks]


def report(s: Session, provider: str, days: Optional[int] = None, now: Optional[datetime] = None) -> dict:
    """Everything on the page, for one insurer's claims received in the last `days` days (all of them when None)."""
    from .claims import rejection_summary
    now = now or datetime.now(timezone.utc)
    rows = list(s.exec(select(ClaimRow).where(ClaimRow.provider == provider)))
    if days:
        rows = [r for r in rows if aware(r.created_at) >= now - timedelta(days=days)]
    trail = defaultdict(list)
    if rows:
        for e in s.exec(select(AuditEvent).where(AuditEvent.claim_id.in_([r.id for r in rows])).order_by(AuditEvent.id)):
            trail[e.claim_id].append(e)

    paid = [r for r in rows if r.claim_type != "preauth" and r.state in (S.APPROVED.value, S.SETTLEMENT.value)]
    claimed = payable = 0
    cuts, hospitals = Counter(), defaultdict(lambda: dict(claims=0, claimed=0, payable=0))
    for r in rows:
        hospitals[r.hospital or r.submitted_by or "-"]["claims"] += 1
    for r in paid:
        bd = (json.loads(r.decision_json or "{}").get("decision") or {}).get("breakdown") or {}
        claimed += bd.get("claimed", 0)
        payable += bd.get("payable", 0)
        h = hospitals[r.hospital or r.submitted_by or "-"]
        h["claimed"] += bd.get("claimed", 0)
        h["payable"] += bd.get("payable", 0)
        for x in bd.get("disallowed", []):
            cuts[x["reason"]] += x["amount"]
    rejected = [r for r in rows if r.state == S.REJECTED.value]
    # one main reason per claim; anything that is not a policy rule (a duplicate, documents that do not match) keeps its own title
    why = Counter(((rejection_summary(r) or {}).get("reasons") or [{}])[0].get("title") or "Reviewer's decision" for r in rejected)
    decided = sum(len(answers(trail[r.id])) for r in rows)
    overrides = sum(e.action == "override" for r in rows for e in trail[r.id])
    appeals = [a for r in rows if (a := json.loads(r.decision_json or "{}").get("appeal"))]
    return dict(
        days=days, claims=len(rows), waiting=sum(r.state == S.REVIEWER_QUEUE.value for r in rows),
        approved=sum(r.state in (S.APPROVED.value, S.SETTLEMENT.value) for r in rows), rejected=len(rejected),
        money=dict(claims=len(paid), claimed=round(claimed), payable=round(payable), not_covered=round(claimed - payable)),
        ai=dict(decisions=decided, agreed=max(0, decided - overrides), agreed_pct=_pct(max(0, decided - overrides), decided)),
        appeals=dict(raised=len(appeals), accepted=sum(a.get("outcome") == "approved" for a in appeals),
                     open=sum(not a.get("outcome") for a in appeals)),
        time_limits=_time_limits(rows, trail, now), weeks=_weeks(rows, trail, now),
        deductions=[dict(reason=k, amount=round(v)) for k, v in cuts.most_common(6)],
        rejections=[dict(reason=k, claims=v) for k, v in why.most_common(6)],
        hospitals=sorted((dict(name=k, **{a: round(b) for a, b in v.items()}) for k, v in hospitals.items()),
                         key=lambda h: (-h["claims"], h["name"]))[:10])
