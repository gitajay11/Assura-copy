"""Billing audit: duplicate lines, non-payable items, arithmetic, benchmark inflation."""
import re
from typing import Optional

from ..schemas import BillLine, Claim, Flag, FlagKind
from .refdata import RefData


def line_key(l: BillLine) -> tuple:
    return (l.description.lower(), l.date, l.qty, l.unit_price)


def duplicate_indexes(lines: list[BillLine]) -> set[int]:
    """Indexes of repeat occurrences (the first occurrence is kept)."""
    seen, dups = set(), set()
    for i, l in enumerate(lines):
        k = line_key(l)
        if k in seen:
            dups.add(i)
        seen.add(k)
    return dups


def is_non_payable(desc: str, ref: RefData) -> bool:
    d = desc.lower()
    return any(k in d for k in ref.rules["non_payables"])


def _kw_hit(kw: str, text: str) -> bool:
    return re.search(rf"\b{re.escape(kw)}\b", text) is not None if len(kw) <= 4 else kw in text


def match_benchmark(desc: str, ref: RefData) -> Optional[dict]:
    d = desc.lower()
    best, best_len = None, 0
    for b in ref.benchmarks:
        for kw in b["keywords"]:
            if _kw_hit(kw, d) and len(kw) > best_len:
                best, best_len = b, len(kw)
    return best


def unit_price(l: BillLine) -> float:
    """Per-unit price. Lines like 'ABG x3' carry the multiplier in the description, not in qty."""
    m = re.search(r"\bx\s*(\d+)\s*$", l.description.lower())
    n = int(m.group(1)) if m else 1
    return l.unit_price / (n if n > 0 else 1)


def inflation_flags(c: Claim, ref: RefData) -> list[Flag]:
    pct = ref.rules["billing"]["inflation_threshold_pct"]
    flags = []
    for l in c.bill_lines:
        b = match_benchmark(l.description, ref)
        if not b:
            continue
        ceiling = b["typical_max"] * (1 + pct / 100)
        up = unit_price(l)
        if up > ceiling:
            flags.append(Flag(
                kind=FlagKind.BILLING, severity="medium",
                message=f"{l.description}: Rs.{up:,.0f} {b['unit']} vs typical Rs.{b['typical_min']:,.0f}-"
                        f"{b['typical_max']:,.0f} ({up / b['typical_max']:.1f}x the typical maximum)",
                evidence=f"benchmark {b['item_key']}; flagged above {pct}% over typical max (Rs.{ceiling:,.0f})"))
    return flags


def preauth_overrun_flags(c: Claim, ref: RefData) -> list[Flag]:
    """The final bill should be close to what the hospital estimated when it asked for cashless approval."""
    pct = ref.rules["billing"]["preauth_overrun_pct"]
    total = c.bill_total if c.bill_total is not None else sum(l.amount for l in c.bill_lines)
    if not c.estimated_cost or not total or total <= c.estimated_cost * (1 + pct / 100):
        return []
    over = (total / c.estimated_cost - 1) * 100
    return [Flag(kind=FlagKind.BILLING, severity="medium",
                 message=f"Final bill Rs.{total:,.0f} is {over:.0f}% above the pre-authorisation estimate "
                         f"Rs.{c.estimated_cost:,.0f}",
                 evidence=f"flagged when the bill exceeds the estimate by more than {pct}%")]


_STOP = {"inj", "injection", "tab", "tablet", "cap", "capsule", "syp", "syrup", "drops", "eye", "ear", "oral", "iv"}


def _drug_key(desc: str) -> Optional[str]:
    """The drug name inside a bill line such as 'Inj. Ceftriaxone 1g' or 'Eye drops - Moxifloxacin 0.5%'."""
    for w in re.findall(r"[a-z]{4,}", desc.lower()):
        if w not in _STOP:
            return w
    return None


def prescription_flags(c: Claim, ref: RefData) -> list[Flag]:
    """Pharmacy lines should be drugs the doctor prescribed. Only checked when a prescription was submitted."""
    if not c.medications:
        return []
    prescribed = " ".join(c.medications).lower()
    skip = ref.rules["billing"].get("non_drug_pharmacy_terms", [])
    flags = []
    for l in c.bill_lines:
        key = _drug_key(l.description)
        if l.category != "pharmacy" or not key or any(t in l.description.lower() for t in skip):
            continue
        if key not in prescribed:
            flags.append(Flag(kind=FlagKind.BILLING, severity="medium",
                              message=f"{l.description} (Rs.{l.amount:,.0f}) is billed but not found on the submitted prescription",
                              evidence=f"prescribed: {', '.join(c.medications)}"))
    return flags


def audit(c: Claim, ref: RefData) -> list[Flag]:
    cfg = ref.rules["billing"]
    flags: list[Flag] = []
    cid = cfg["duplicate_clause_id"]
    for i in sorted(duplicate_indexes(c.bill_lines)):
        l = c.bill_lines[i]
        flags.append(Flag(kind=FlagKind.DUPLICATE, severity="medium",
                          message=f"Duplicate bill line: {l.description} (Rs.{l.amount:,.0f}) billed more than once",
                          evidence=f"Clause {cid}: {ref.clause_text(cid)}"))
    s = sum(l.amount for l in c.bill_lines)
    if c.bill_total is not None and c.bill_lines and abs(s - c.bill_total) > cfg["amount_tolerance"]:
        flags.append(Flag(kind=FlagKind.BILLING, severity="high",
                          message=f"Bill total Rs.{c.bill_total:,.0f} does not equal the sum of its lines Rs.{s:,.0f}"))
    return flags + inflation_flags(c, ref) + preauth_overrun_flags(c, ref) + prescription_flags(c, ref)
