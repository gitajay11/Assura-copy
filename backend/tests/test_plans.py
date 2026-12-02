"""Plan tiers: Silver, Gold (the base rule pack) and Platinum change the rule parameters and the quoted clause text."""
import pytest

from app.engine.coverage import run_rules
from app.engine.payable import compute, room_cap_per_day
from app.engine.refdata import load
from app.schemas import Claim, RuleStatus

REF = load()
GOLD = REF.policies["ASR-HLT-24-0101"]
SILVER = REF.policies["ASR-HLT-26-0131"]
PLATINUM = REF.policies["ASR-HLT-26-0132"]
APPENDIX = dict(diagnosis="Acute appendicitis", procedure="Laparoscopic appendectomy")
SENIOR = dict(patient_dob="1959-02-09", admission_date="2026-12-01")        # 67 at admission
YOUNG = dict(patient_dob="1990-01-01", admission_date="2026-12-01")


def test_three_plans_exist_with_their_own_sum_insured():
    assert (SILVER["plan"], GOLD["plan"], PLATINUM["plan"]) == ("Assura Shield Silver", "Assura Shield Gold", "Assura Shield Platinum")
    assert (SILVER["sum_insured"], GOLD["sum_insured"], PLATINUM["sum_insured"]) == (300000, 500000, 1000000)
    assert {p["plan"] for p in REF.policies.values()} >= {"Assura Shield Silver", "Assura Shield Platinum"}


def test_plan_overrides_point_at_real_rules_and_clauses():
    for name, plan in REF.rules["plans"].items():
        for rid, params in plan.get("rules", {}).items():
            assert rid in REF.rule_by_id, f"{name}: unknown rule {rid}"
            assert set(params) <= set(REF.rule_by_id[rid]), f"{name}/{rid}: parameter the rule does not have"
        for cid in plan.get("clause_text", {}):
            assert cid in REF.clauses, f"{name}: unknown clause {cid}"


def test_gold_and_unknown_plans_use_the_base_pack():
    bronze = {**GOLD, "plan": "Bronze"}
    for pol in (GOLD, bronze, None):
        assert REF.rule("R10_COPAY", pol) is REF.rule_by_id["R10_COPAY"]
        assert REF.clause_text("7.1", pol) == REF.clause_text("7.1")
    assert "10%" in REF.clause_text("7.1", GOLD)


def test_copay_differs_by_plan():
    c = Claim(**APPENDIX, **SENIOR, estimated_cost=100000)
    pay = {n: compute(c, REF, p, estimate_only=True)[0] for n, p in (("gold", GOLD), ("silver", SILVER), ("platinum", PLATINUM))}
    assert pay["gold"].payable == 90000          # 10% from 60
    assert pay["silver"].payable == 80000        # 20% from 55
    assert pay["platinum"].payable == 100000     # no co-pay
    assert pay["platinum"].disallowed == [] and pay["platinum"].patient_owes == 0
    young = Claim(**APPENDIX, **YOUNG, estimated_cost=100000)
    assert compute(young, REF, SILVER, estimate_only=True)[0].payable == 100000     # below the plan's age


def test_cataract_sublimit_differs_by_plan():
    c = Claim(diagnosis="Senile cataract", procedure="Phacoemulsification", **YOUNG, estimated_cost=100000)
    got = {n: compute(c, REF, p, estimate_only=True)[0].payable for n, p in (("gold", GOLD), ("silver", SILVER), ("platinum", PLATINUM))}
    assert got == {"gold": 40000, "silver": 25000, "platinum": 60000}


def test_room_cap_scales_with_the_plan_and_its_sum_insured():
    cap = lambda pol, desc="Private room": room_cap_per_day(None, desc, pol["sum_insured"], REF, pol)
    assert (cap(SILVER), cap(GOLD), cap(PLATINUM)) == (3000, 5000, 15000)
    assert (cap(SILVER, "ICU bed"), cap(GOLD, "ICU bed"), cap(PLATINUM, "ICU bed")) == (6000, 10000, 30000)


def _rule(results, rid):
    return next(r for r in results if r.rule_id == rid)


def _run(claim, pol):
    _, st = compute(claim, REF, pol, estimate_only=True)
    return run_rules(claim, REF, pol, st)


def test_waiting_periods_and_quoted_clauses_follow_the_plan():
    """17 months after inception: cataract is still inside Gold's 24 and Silver's 36 months, but past Platinum's 12."""
    dates = dict(inception_date="2025-01-01", period_start="2026-01-01", period_end="2027-12-31")
    c = Claim(diagnosis="Senile cataract", procedure="Phacoemulsification", patient_dob="1990-01-01",
              admission_date="2026-06-15", estimated_cost=20000)
    r = {n: _rule(_run(c, {**p, **dates}), "R04_SPECIFIC_WAIT") for n, p in (("gold", GOLD), ("silver", SILVER), ("platinum", PLATINUM))}
    assert (r["gold"].status, r["silver"].status, r["platinum"].status) == (RuleStatus.FAIL, RuleStatus.FAIL, RuleStatus.PASS)
    assert "24 months" in r["gold"].clause_text and "36 months" in r["silver"].clause_text and "12 months" in r["platinum"].clause_text
    assert "36-month" in r["silver"].evidence and "12" in r["platinum"].evidence


def test_initial_wait_is_shorter_on_platinum():
    """20 days after inception: inside Gold's 30-day wait, past Platinum's 15."""
    dates = dict(inception_date="2026-06-01", period_start="2026-06-01", period_end="2027-05-31")
    c = Claim(**APPENDIX, patient_dob="1990-01-01", admission_date="2026-06-21", estimated_cost=20000)
    assert _rule(_run(c, {**GOLD, **dates}), "R02_INITIAL_WAIT").status == RuleStatus.FAIL
    p = _rule(_run(c, {**PLATINUM, **dates}), "R02_INITIAL_WAIT")
    assert p.status == RuleStatus.PASS and "15 days" in p.clause_text


def test_platinum_has_no_copay_and_says_so():
    c = Claim(**APPENDIX, **SENIOR, estimated_cost=100000)
    plat = _rule(_run(c, PLATINUM), "R10_COPAY")
    assert plat.status == RuleStatus.PASS and "no co-payment" in plat.evidence.lower() and plat.amount_impact == 0
    assert "no co-payment" in plat.clause_text.lower()
    gold = _rule(_run(c, GOLD), "R10_COPAY")
    assert gold.amount_impact == 10000 and "10%" in gold.clause_text
