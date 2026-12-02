"""Coverage rules R01-R12. Each result cites its clause, quotes the clause text and states the evidence.
Status semantics: FAIL / REVIEW route to a human; PASS with amount_impact is informational."""
from typing import Optional

from ..schemas import Claim, RuleResult, RuleStatus
from .payable import Steps
from .refdata import RefData
from .util import claim_age, clinical_text, field_conf, months_between, to_date

P, F, R = RuleStatus.PASS, RuleStatus.FAIL, RuleStatus.REVIEW


def _res(ref: RefData, rid: str, status: RuleStatus, evidence: str, conf: float, impact: float = 0.0,
         policy: Optional[dict] = None) -> RuleResult:
    cid = ref.rule_by_id[rid]["clause_id"]
    return RuleResult(rule_id=rid, status=status, clause_id=cid, clause_text=ref.clause_text(cid, policy),
                      evidence=evidence, amount_impact=impact, confidence=conf)


def _hit(text: str, kws: list[str]) -> Optional[str]:
    return next((k for k in kws if k in text), None)


def run_rules(c: Claim, ref: RefData, policy: Optional[dict], st: Steps) -> list[RuleResult]:
    out: list[RuleResult] = []
    add = lambda *a, **k: out.append(_res(ref, *a, policy=policy, **k))
    adm = to_date(c.admission_date)
    text = clinical_text(c)
    c_adm = field_conf(c, "admission_date", "policy_no")
    c_dx = field_conf(c, "diagnosis", "procedure") if any(f.name in ("diagnosis", "procedure") for f in c.fields) else 0.9

    if not policy or not adm:
        why = "Policy number not found in the policy master" if not policy else "Admission date not readable"
        for rid in ("R01_POLICY_ACTIVE", "R02_INITIAL_WAIT", "R03_PED_WAIT", "R04_SPECIFIC_WAIT"):
            add(rid, R, f"{why}; cannot verify.", 0.5)
    else:
        start, end = to_date(policy["period_start"]), to_date(policy["period_end"])
        inception = to_date(policy["inception_date"])
        months = months_between(inception, adm)

        ok = start <= adm <= end
        add("R01_POLICY_ACTIVE", P if ok else F,
            f"Admission {adm} is {'within' if ok else 'outside'} the policy period {start} to {end}.", c_adm)

        cfg = ref.rule("R02_INITIAL_WAIT", policy)
        days = (adm - inception).days
        exempt = _hit(text, cfg["exempt_keywords"])
        if days >= cfg["days"] or exempt:
            note = f" (exempt: accident keyword '{exempt}')" if exempt and days < cfg["days"] else ""
            add("R02_INITIAL_WAIT", P, f"{days} days since inception {inception}; waiting period is {cfg['days']} days{note}.", c_adm)
        else:
            add("R02_INITIAL_WAIT", F, f"Only {days} days since inception {inception}; {cfg['days']}-day initial wait applies.", c_adm)

        cfg = ref.rule("R03_PED_WAIT", policy)
        ped_hit = None
        for declared in policy.get("declared_ped", []):
            for group, kws in cfg["ped_keywords"].items():
                if _hit(declared.lower(), [group] + kws) and _hit(text, kws):
                    ped_hit = (declared, _hit(text, kws))
        if ped_hit and months < cfg["months"]:
            add("R03_PED_WAIT", R,
                f"Declared pre-existing condition '{ped_hit[0]}' appears linked to the diagnosis (matched '{ped_hit[1]}'). "
                f"Only {months} months since inception; {cfg['months']}-month wait applies. Reviewer to confirm the link.",
                min(c_dx, 0.75))
        elif ped_hit:
            add("R03_PED_WAIT", P, f"Declared condition '{ped_hit[0]}' linked, but {months} months >= {cfg['months']}-month wait.", c_dx)
        else:
            add("R03_PED_WAIT", P, "No declared pre-existing condition matches the diagnosis.", c_dx)

        cfg = ref.rule("R04_SPECIFIC_WAIT", policy)
        name = next((n for n, kws in cfg["procedures"].items() if _hit(text, kws)), None)
        if name and months < cfg["months"]:
            add("R04_SPECIFIC_WAIT", F,
                f"{name.replace('_', ' ').title()} is under a {cfg['months']}-month waiting period; only {months} months since inception {inception}.", c_dx)
        elif name:
            add("R04_SPECIFIC_WAIT", P, f"{name} waiting period of {cfg['months']} months served ({months} months).", c_dx)
        else:
            add("R04_SPECIFIC_WAIT", P, "Procedure is not subject to a specific waiting period.", c_dx)

    cfg = ref.rule_by_id["R05_EXCLUSION"]
    ex = next(((cat, k) for cat, kws in cfg["categories"].items() if (k := _hit(text, kws))), None)
    if ex:
        add("R05_EXCLUSION", F, f"Diagnosis/procedure matches the {ex[0]} exclusion (term '{ex[1]}').", c_dx)
    else:
        add("R05_EXCLUSION", P, "No excluded category matches the diagnosis or procedure.", c_dx)

    c_room = field_conf(c, "room_rent_per_day", "room_type")
    if st.room_cap_per_day is None:
        add("R06_ROOM_RENT", P, "No room rent line to test against the cap.", c_room)
        add("R07_PROPORTIONATE", P, "Room cap not breached; no proportionate deduction.", c_room)
    elif st.ratio is None:
        add("R06_ROOM_RENT", P, f"Room rent Rs.{st.room_rate:,.0f}/day is within the cap of Rs.{st.room_cap_per_day:,.0f}/day.", c_room)
        add("R07_PROPORTIONATE", P, "Room cap not breached; no proportionate deduction.", c_room)
    else:
        add("R06_ROOM_RENT", F,
            f"Room rent Rs.{st.room_rate:,.0f}/day exceeds the cap of Rs.{st.room_cap_per_day:,.0f}/day; "
            f"Rs.{st.room_cap:,.0f} above the cap is disallowed.", c_room, st.room_cap)
        add("R07_PROPORTIONATE", F,
            f"Other charges that scale with room category are reduced to {st.ratio:.1%} "
            f"(cap / rate): {', '.join(st.items.get('proportionate', []))}.", c_room, st.proportionate)

    if st.sublimit_name is None:
        add("R08_SUBLIMIT", P, "No procedure sub-limit applies.", c_dx)
    elif st.sublimit:
        add("R08_SUBLIMIT", F, f"{st.sublimit_name.title()} sub-limit of Rs.{st.sublimit_amount:,.0f} exceeded; "
                               f"Rs.{st.sublimit:,.0f} disallowed.", c_dx, st.sublimit)
    else:
        add("R08_SUBLIMIT", P, f"Eligible amount is within the {st.sublimit_name} sub-limit of Rs.{st.sublimit_amount:,.0f}.", c_dx)

    h = ref.hospitals.get((c.hospital or "").lower())
    c_h = field_conf(c, "hospital")
    if h is None:
        add("R09_NETWORK", R, f"Hospital '{c.hospital}' is not in the hospital master; network status unknown.", c_h)
    elif h["network"]:
        add("R09_NETWORK", P, f"{h['name']} is a network hospital; cashless is available.", c_h)
    else:
        add("R09_NETWORK", F, f"{h['name']} is not a network hospital; cashless is not available. Route to reimbursement.", c_h)

    cfg = ref.rule("R10_COPAY", policy)
    age = claim_age(c)
    c_age = field_conf(c, "patient_dob", "patient_age")
    if not cfg["percent"]:
        add("R10_COPAY", P, "This plan has no co-payment.", c_age)
    elif age is not None and age >= cfg["age_at_least"]:
        add("R10_COPAY", P, f"Patient is {age}; {cfg['percent']}% co-payment of Rs.{st.copay:,.0f} applies.", c_age, st.copay)
    else:
        add("R10_COPAY", P, f"Patient age {age}; no co-payment (applies from {cfg['age_at_least']}).", c_age)

    if policy is None:
        add("R11_SI_BALANCE", R, "Sum insured unknown without the policy record.", 0.5)
    elif st.si_balance:
        add("R11_SI_BALANCE", F, f"Claim exceeds the remaining sum insured; Rs.{st.si_balance:,.0f} disallowed.", 0.95, st.si_balance)
    else:
        add("R11_SI_BALANCE", P, f"Within the remaining sum insured of Rs.{policy['sum_insured'] - policy['si_utilized']:,.0f}.", 0.95)

    np_items = st.items.get("non_payables", [])
    add("R12_NON_PAYABLE", P,
        f"{len(np_items)} non-payable item(s) of Rs.{st.non_payables:,.0f}: {', '.join(np_items)}." if np_items
        else "No non-payable items on the bill.", field_conf(c, "bill_total"), st.non_payables)
    return out
