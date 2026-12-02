"""Deterministic payable calculation. Follows rules.yaml `amount_order` exactly:
duplicates (8.2) -> non-payables (8.1) -> room cap + proportionate (5.1/5.2) -> sub-limit (5.3)
-> co-pay (7.1) -> sum-insured balance (7.2). Every rupee removed is itemised with its clause."""
from dataclasses import dataclass, field
from typing import Optional

from ..schemas import BillLine, Claim, PayableBreakdown
from .billing import duplicate_indexes, is_non_payable
from .refdata import RefData
from .util import claim_age, clinical_text, half_up


@dataclass
class Steps:
    """Per-step totals so rule results can quote the same numbers the breakdown uses."""
    duplicates: float = 0
    non_payables: float = 0
    room_cap: float = 0
    proportionate: float = 0
    sublimit: float = 0
    copay: float = 0
    si_balance: float = 0
    room_cap_per_day: Optional[float] = None
    room_rate: Optional[float] = None
    ratio: Optional[float] = None
    sublimit_name: Optional[str] = None
    sublimit_amount: Optional[float] = None
    items: dict = field(default_factory=dict)  # step -> list of descriptions


def room_cap_per_day(room_type: Optional[str], desc: str, si: float, ref: RefData, policy: Optional[dict] = None) -> float:
    cfg = ref.rule("R06_ROOM_RENT", policy)
    icu = "icu" in f"{room_type or ''} {desc}".lower()
    return si * (cfg["icu_pct_of_si"] if icu else cfg["room_pct_of_si"]) / 100


def sublimit_for(c: Claim, ref: RefData, policy: Optional[dict] = None) -> Optional[tuple[str, float]]:
    text = clinical_text(c)
    procs = ref.rule("R04_SPECIFIC_WAIT", policy)["procedures"]
    for name, limit in ref.rule("R08_SUBLIMIT", policy)["limits"].items():
        if any(k in text for k in procs.get(name, [name])):
            return name, float(limit)
    return None


def compute(c: Claim, ref: RefData, policy: Optional[dict],
            estimate_only: bool = False) -> tuple[PayableBreakdown, Steps]:
    st = Steps()
    # A pre-authorization has no bill yet: the hospital's estimated cost stands in for it, and only the limits that
    # do not depend on bill lines (sub-limit, co-pay, sum-insured balance) are applied.
    lines = [] if estimate_only else c.bill_lines
    claimed = (c.estimated_cost or 0.0) if estimate_only else sum(l.amount for l in lines)
    out: list[dict] = []

    def disallow(item: str, amount: float, clause_id: str, reason: str):
        out.append(dict(item=item, amount=amount, clause_id=clause_id, reason=reason))

    dups = duplicate_indexes(lines)
    kept: list[BillLine] = []
    for i, l in enumerate(lines):
        if i in dups:
            disallow(l.description, l.amount, "8.2", "duplicate")
            st.duplicates += l.amount
            st.items.setdefault("duplicates", []).append(l.description)
        elif is_non_payable(l.description, ref):
            disallow(l.description, l.amount, "8.1", "non-payable")
            st.non_payables += l.amount
            st.items.setdefault("non_payables", []).append(l.description)
        else:
            kept.append(l)
    total = claimed if estimate_only else sum(l.amount for l in kept)

    si = float(policy["sum_insured"]) if policy else None
    room = next((l for l in kept if l.category == "room"), None)
    if room and si:
        cap = room_cap_per_day(c.room_type, room.description, si, ref, policy)
        st.room_cap_per_day, st.room_rate = cap, room.unit_price
        if room.unit_price > cap:
            st.ratio = cap / room.unit_price
            st.room_cap = half_up((room.unit_price - cap) * room.qty)
            disallow("Room rent above cap", st.room_cap, "5.1", "room rent cap")
            total -= st.room_cap
            for l in kept:
                if l.category in ref.rule_by_id["R07_PROPORTIONATE"]["applies_to_categories"]:
                    ded = half_up(l.amount * (1 - st.ratio))
                    disallow(l.description, ded, "5.2", "proportionate deduction")
                    st.proportionate += ded
                    st.items.setdefault("proportionate", []).append(l.description)
                    total -= ded

    sub = sublimit_for(c, ref, policy)
    if sub:
        st.sublimit_name, st.sublimit_amount = sub
        if total > sub[1]:
            st.sublimit = total - sub[1]
            disallow(f"{sub[0]} sub-limit", st.sublimit, "5.3", "sub-limit")
            total = sub[1]

    age = claim_age(c)
    cp = ref.rule("R10_COPAY", policy)
    if cp["percent"] and age is not None and age >= cp["age_at_least"]:
        st.copay = half_up(total * cp["percent"] / 100)
        disallow("Co-payment", st.copay, "7.1", "co-pay")
        total -= st.copay

    if policy:
        remaining = si - float(policy.get("si_utilized", 0))
        if total > remaining:
            st.si_balance = total - remaining
            disallow("Sum insured exhausted", st.si_balance, "7.2", "sum insured balance")
            total = remaining

    payable = max(0, total)
    return PayableBreakdown(claimed=claimed, disallowed=out, payable=payable,
                            patient_owes=claimed - payable), st
