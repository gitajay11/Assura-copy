"""Small pure helpers shared by the engines."""
from datetime import date
from typing import Optional

from ..schemas import Claim


def half_up(x: float) -> int:
    return int(x + 0.5)


def to_date(s: Optional[str]) -> Optional[date]:
    try:
        return date.fromisoformat(s) if s else None
    except ValueError:
        return None


def months_between(a: date, b: date) -> int:
    """Whole months from a to b (b later)."""
    return (b.year - a.year) * 12 + (b.month - a.month) - (1 if b.day < a.day else 0)


def age_on(dob: Optional[str], on: Optional[str]) -> Optional[int]:
    d, o = to_date(dob), to_date(on)
    if not d or not o:
        return None
    return o.year - d.year - ((o.month, o.day) < (d.month, d.day))


def claim_age(c: Claim) -> Optional[int]:
    a = age_on(c.patient_dob, c.admission_date)
    return a if a is not None else c.patient_age


def clinical_text(c: Claim) -> str:
    return f"{c.diagnosis or ''} {c.procedure or ''}".lower()


def nights(c: Claim) -> Optional[int]:
    a, d = to_date(c.admission_date), to_date(c.discharge_date)
    return (d - a).days if a and d else None


def field_conf(c: Claim, *names: str) -> float:
    """Confidence of a rule = weakest input field it relied on."""
    vals = [f.confidence for f in c.fields if f.name in names and f.value is not None]
    return round(min(vals), 3) if vals else 0.5


def room_line(c: Claim):
    return next((l for l in c.bill_lines if l.category == "room"), None)
