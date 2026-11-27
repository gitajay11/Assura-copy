"""One test per planted scenario: the engines must reproduce each packet's ground truth.
Runs offline from the committed LLM cache; the engines themselves never call an LLM."""
import json
from pathlib import Path

import pytest

from app.config import settings
from app.engine.aggregate import evaluate
from app.engine.refdata import load
from app.extract.pipeline import process_packet
from app.schemas import ClaimState, Recommendation, RuleStatus

ROOT = Path(__file__).resolve().parents[2]
TRUTHS = {t["packet_id"]: t for t in (json.loads(p.read_text(encoding="utf-8"))
                                      for p in sorted((ROOT / "data" / "packets").glob("p*/ground_truth.json")))}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(settings, "llm_offline", True)


_cache: dict = {}


def run(pid: str):
    if pid not in _cache:
        t = TRUTHS[pid]
        prior = []
        if t["expected"]["duplicate_of"]:
            o = TRUTHS[t["expected"]["duplicate_of"]]["claim"]
            prior = [dict(claim_id=t["expected"]["duplicate_of"], policy_no=o["policy_no"],
                          admission_date=o["admission_date"], hospital=o["hospital"])]
        _cache[pid] = evaluate(process_packet(ROOT / "data" / "packets" / t["folder"]), prior_claims=prior)
    return _cache[pid]


def rules_with(ev, status):
    return {r.rule_id for r in ev.rule_results if r.status == status}


@pytest.mark.parametrize("pid", sorted(TRUTHS))
def test_matches_ground_truth(pid):
    exp, ev = TRUTHS[pid]["expected"], run(pid)
    d = ev.decision
    assert d.recommendation.value == exp["recommendation"]
    assert d.needs_reviewer == exp["needs_reviewer"]
    assert ev.next_state.value == exp["expected_state"]
    assert ev.missing_docs == exp["missing_docs"]
    assert {f.kind.value for f in ev.flags} == set(exp["flag_kinds"])
    assert rules_with(ev, RuleStatus.FAIL) == set(exp["rules_failed"])
    assert rules_with(ev, RuleStatus.REVIEW) == set(exp["rules_review"])
    if exp["money"]:
        bd, m = d.breakdown, exp["money"]
        assert bd.claimed == m["claimed"]
        assert abs(bd.payable - m["payable"]) <= 1
        assert abs(bd.patient_owes - m["patient_owes"]) <= 1
        got = sorted((x["item"], round(x["amount"]), x["clause_id"]) for x in bd.disallowed)
        want = sorted((x["item"], round(x["amount"]), x["clause_id"]) for x in m["disallowed"])
        assert got == want
    else:
        assert d.breakdown is None


@pytest.mark.parametrize("pid", sorted(TRUTHS))
def test_every_rule_result_cites_its_clause(pid):
    ref = load()
    for r in run(pid).rule_results:
        assert r.clause_id in ref.clauses and r.clause_text == ref.clauses[r.clause_id]["text"]
        assert r.evidence


def test_clean_claims_are_auto_ready_and_scan_is_not():
    assert not run("p01").decision.needs_reviewer and not run("p02").decision.needs_reviewer
    assert run("p15").decision.confidence < 0.80 and run("p15").decision.needs_reviewer


def test_flagged_details():
    assert any("Ceftriaxone" in f.message for f in run("p11").flags if f.kind.value == "BILLING")
    dups = [f.message for f in run("p10").flags if f.kind.value == "DUPLICATE"]
    assert len(dups) == 2 and any("CBC" in m for m in dups) and any("Pantoprazole" in m for m in dups)
    assert run("p13").flags[0].severity == "high" and run("p16").flags[0].severity == "medium"
    assert run("p14").decision.recommendation == Recommendation.REJECT
    assert run("p02").decision.breakdown.disallowed[-1]["item"] == "Co-payment"


def test_state_is_incomplete_for_missing_docs_and_owner_is_hospital():
    for pid in ("p03", "p04"):
        ev = run(pid)
        assert ev.next_state == ClaimState.INCOMPLETE and ev.owner.value == "Hospital"
