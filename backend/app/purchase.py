"""Buying a policy in the patient portal (demo: no payment is taken). Pure helpers: the plan catalogue, an indicative
premium, validation, and issuing a policy record. The rules engine reads the issued policy like any seeded one."""
import json
import secrets
from datetime import date, timedelta
from typing import Optional

from sqlmodel import Session

from .engine.refdata import load
from .models import PurchasedPolicy

PLANS = [   # name must match a plan in policy/rules.yaml (Gold is the base pack); premium is per year for age < 35
    dict(plan="Assura Shield Silver", sum_insured=300000, base_premium=7500, tagline="Essential cover"),
    dict(plan="Assura Shield Gold", sum_insured=500000, base_premium=11000, tagline="Balanced cover"),
    dict(plan="Assura Shield Platinum", sum_insured=1000000, base_premium=19500, tagline="Highest cover, no co-payment"),
]
PED_CHOICES = ["Type 2 Diabetes Mellitus", "Hypertension", "Asthma"]      # the conditions the rule pack knows how to link
MIN_AGE, MAX_AGE = 18, 65


def age_on(dob: str, today: date) -> int:
    d = date.fromisoformat(dob)
    return today.year - d.year - ((today.month, today.day) < (d.month, d.day))


def premium(base: int, age: int) -> int:
    """Indicative yearly premium incl. tax: the plan's base, loaded for age."""
    factor = 1.0 if age < 35 else 1.25 if age < 45 else 1.6 if age < 55 else 2.1
    return int(round(base * factor / 10) * 10)


def catalogue(today: Optional[date] = None, dob: Optional[str] = None) -> list[dict]:
    """Each plan with its headline terms taken from the rule pack, so the text can never disagree with what is enforced."""
    ref, today = load(), today or date.today()
    age = age_on(dob, today) if dob else None
    out = []
    for p in PLANS:
        pol = dict(plan=p["plan"])
        room, cop = ref.rule("R06_ROOM_RENT", pol), ref.rule("R10_COPAY", pol)
        out.append(dict(
            plan=p["plan"], tagline=p["tagline"], sum_insured=p["sum_insured"], base_premium=p["base_premium"],
            premium=premium(p["base_premium"], age) if age is not None else None, age=age,
            highlights=[
                f"Room rent up to {room['room_pct_of_si']:g}% of the sum insured per day",
                f"Pre-existing diseases covered after {ref.rule('R03_PED_WAIT', pol)['months']} months",
                f"{ref.rule('R02_INITIAL_WAIT', pol)['days']}-day initial waiting period",
                (f"{cop['percent']}% co-payment from age {cop['age_at_least']}" if cop["percent"] else "No co-payment at any age"),
            ]))
    return out


def validate(provider: str, plan: str, dob: str, gender: str, ped: list[str], today: Optional[date] = None) -> int:
    """Returns the holder's age or raises ValueError with a user-facing message."""
    today = today or date.today()
    if provider not in load().providers:
        raise ValueError("Choose an insurance provider")
    if plan not in {p["plan"] for p in PLANS}:
        raise ValueError("Choose a plan")
    if gender not in ("M", "F", "O"):
        raise ValueError("Choose a gender")
    try:
        d = date.fromisoformat(dob)
    except (TypeError, ValueError):
        raise ValueError("Enter your date of birth")
    if d > today:
        raise ValueError("Date of birth cannot be in the future")
    age = age_on(dob, today)
    if age < MIN_AGE or age > MAX_AGE:
        raise ValueError(f"This policy is for people aged {MIN_AGE} to {MAX_AGE}")
    if any(x not in PED_CHOICES for x in ped):
        raise ValueError("Choose pre-existing conditions from the list")
    return age


class DobDiffers(ValueError):
    """The date of birth is not the one on the buyer's earlier policies: allowed, but only once they confirm it."""


def earlier_details(policy_nos: list[str]) -> dict:
    """The dates of birth and genders on the policies the buyer already has, newest policy first, without repeats."""
    book = load().policies
    old = sorted(filter(None, (book.get(n) for n in policy_nos)), key=lambda p: p.get("inception_date") or "", reverse=True)
    return {out: list(dict.fromkeys(p[k] for p in old if p.get(k))) for out, k in (("dobs", "dob"), ("genders", "gender"))}


def check_same_person(earlier: dict, dob: str, gender: str, confirm_dob: bool = False) -> None:
    """A buyer covers themselves, so the details should match their earlier policies. A different gender is refused; a
    different date of birth needs a confirmation (it may be the old one that was typed wrong)."""
    if earlier["genders"] and gender not in earlier["genders"]:
        raise ValueError("The gender does not match your earlier policy. Please choose the same gender.")
    if earlier["dobs"] and dob not in earlier["dobs"] and not confirm_dob:
        raise DobDiffers("The date of birth is different from your earlier policy. Please check it, or confirm that it is correct.")


def issue(s: Session, patient_id: str, holder_name: str, provider: str, plan: str, dob: str, gender: str, ped: list[str],
          today: Optional[date] = None) -> PurchasedPolicy:
    """Create the policy, effective today for one year. The caller commits."""
    today = today or date.today()
    age = validate(provider, plan, dob, gender, ped, today)
    spec = next(p for p in PLANS if p["plan"] == plan)
    end = today.replace(year=today.year + 1) - timedelta(days=1) if not (today.month == 2 and today.day == 29) else date(today.year + 1, 2, 28)
    row = PurchasedPolicy(patient_id=patient_id, policy_no=f"PENDING-{secrets.token_hex(8)}", provider=provider,
                          plan=plan, holder_name=holder_name, dob=dob, gender=gender, sum_insured=spec["sum_insured"],
                          premium=premium(spec["base_premium"], age), inception_date=today.isoformat(),
                          period_start=today.isoformat(), period_end=end.isoformat(), declared_ped=json.dumps(sorted(ped)))
    s.add(row)
    s.flush()                                              # gives the row its id, which makes the policy number unique
    row.policy_no = f"ASR-HLT-{today:%y}-{5000 + row.id}"
    return row


def owned(s: Session, patient_id: str) -> list[str]:
    from sqlmodel import select
    return [r.policy_no for r in s.exec(select(PurchasedPolicy).where(PurchasedPolicy.patient_id == patient_id).order_by(PurchasedPolicy.id))]
