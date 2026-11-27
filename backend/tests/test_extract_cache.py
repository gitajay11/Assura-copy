"""Regression: all 16 packets must extract correctly from the committed LLM cache (no network)."""
import json
from pathlib import Path

import pytest

from app.config import settings
from app.extract.pipeline import process_packet

ROOT = Path(__file__).resolve().parents[2]
TRUTHS = [json.loads(p.read_text(encoding="utf-8"))
          for p in sorted((ROOT / "data" / "packets").glob("p*/ground_truth.json"))]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(settings, "llm_offline", True)  # a cache miss fails the test instead of calling the API


@pytest.mark.parametrize("t", TRUTHS, ids=[t["packet_id"] for t in TRUTHS])
def test_packet_extraction_matches_ground_truth(t):
    pe = process_packet(ROOT / "data" / "packets" / t["folder"])
    assert set(pe.docs) == set(t["files"])
    c = t["claim"]
    assert pe.claim.policy_no == c["policy_no"]
    assert pe.claim.admission_date == c["admission_date"]
    assert pe.claim.bill_total == c["bill_total"]
    if "bill" in t["documents"]:
        want = t["documents"]["bill"]["bill_lines"]
        got = pe.docs["bill"].bill_lines
        assert [(l.description, l.amount, l.category) for l in got] == \
               [(l["description"], l["amount"], l["category"]) for l in want]
        assert pe.docs["bill"].fields["bill_total"].confidence >= 0.9 or t["expected"]["expect_low_confidence"]


def test_planted_signals_survive_extraction():
    by = {t["packet_id"]: process_packet(ROOT / "data" / "packets" / t["folder"]) for t in TRUTHS
          if t["packet_id"] in ("p01", "p12", "p15", "p16", "p13")}
    assert {c.field for c in by["p12"].conflicts} == {"patient_name", "patient_age"}
    assert not by["p01"].conflicts
    assert by["p01"].claim.los_justification is None          # "uneventful" is not a justification
    assert by["p13"].claim.los_justification is None          # long stay, nothing explaining it
    assert by["p16"].claim.los_justification is not None      # vague fever note is picked up
    threshold = 0.80
    assert min(f.confidence for f in by["p15"].claim.fields) < threshold   # scan -> reviewer
    assert min(f.confidence for f in by["p01"].claim.fields) >= threshold  # clean -> auto-ready eligible
