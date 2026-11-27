"""Rate-limit backoff and per-file failure handling. Offline."""
import shutil
from pathlib import Path

import pytest

from app import llm
from app.config import settings
from app.engine.aggregate import evaluate
from app.extract.pipeline import process_packet
from app.schemas import ClaimState, FlagKind

from test_extract_unit import FakeClient, HTTPErr

ROOT = Path(__file__).resolve().parents[2]
P07 = ROOT / "data" / "packets" / "p07_room_rent_over_cap"
OTPM = ("Request too large for model `qwen` on output tokens per minute (OTPM): Limit 1000, Requested 1738")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "llm_cache_dir", str(tmp_path / "cache"))
    monkeypatch.setattr(settings, "llm_offline", False)
    yield
    llm.set_client(None)


def test_per_minute_limit_waits_for_the_window_not_a_second():
    slept = []
    llm.set_client(FakeClient([HTTPErr(429, OTPM), HTTPErr(429, OTPM), '{"ok": 1}']), sleep=slept.append)
    assert llm.chat_json([{"role": "user", "content": "x"}], vision=True) == {"ok": 1}
    assert slept == [15, 30]


def test_backoff_honours_hints_and_caps():
    assert llm.backoff_seconds(HTTPErr(429, OTPM, retry_after=40), 0) == 40
    assert llm.backoff_seconds(HTTPErr(429, "Limit per minute. Please try again in 1m2.5s"), 0) == 62.5
    assert llm.backoff_seconds(HTTPErr(429, OTPM), 9) == 65
    assert llm.backoff_seconds(HTTPErr(503, "unavailable"), 2) == 4   # non rate-limit: short exponential


def test_vision_gets_more_attempts():
    errs = [HTTPErr(429, OTPM)] * 7 + ['{"ok": 2}']
    llm.set_client(FakeClient(errs), sleep=lambda s: None)
    assert llm.chat_json([{"role": "user", "content": "v"}], vision=True) == {"ok": 2}
    llm.set_client(FakeClient([HTTPErr(429, OTPM)] * 7 + ['{"ok": 2}']), sleep=lambda s: None)
    with pytest.raises(llm.LLMUnavailable):
        llm.chat_json([{"role": "user", "content": "t"}], vision=False)   # text calls keep 6


@pytest.fixture
def packet(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "llm_cache_dir", str(ROOT / "backend" / "llm_cache"))
    monkeypatch.setattr(settings, "llm_offline", True)
    d = tmp_path / "pkt"
    d.mkdir()
    return d


def test_corrupt_extra_file_is_reported_but_claim_still_evaluates(packet):
    for f in P07.glob("*.pdf"):
        shutil.copy(f, packet / f.name)
    (packet / "broken.pdf").write_bytes(b"%PDF-1.4 not really a pdf")
    pe = process_packet(packet)
    assert [x["file"] for x in pe.failed_files] == ["broken.pdf"] and len(pe.docs) == 4
    ev = evaluate(pe)
    assert ev.next_state == ClaimState.REVIEWER_QUEUE and ev.decision.breakdown.payable == 65067
    bad = [f for f in ev.flags if f.kind == FlagKind.UNREADABLE]
    assert len(bad) == 1 and "broken.pdf" in bad[0].message and ev.decision.needs_reviewer


def test_unreadable_required_document_sends_claim_back_to_hospital(packet):
    for f in P07.glob("*.pdf"):
        if f.stem != "bill":
            shutil.copy(f, packet / f.name)
    (packet / "bill.pdf").write_bytes(b"garbage")
    ev = evaluate(process_packet(packet))
    assert ev.next_state == ClaimState.INCOMPLETE and ev.missing_docs == ["bill"]
    assert any(f.kind == FlagKind.UNREADABLE for f in ev.flags) and "bill.pdf" in ev.decision.explanation


def test_llm_outage_is_not_blamed_on_the_file(packet):
    for f in P07.glob("*.pdf"):
        shutil.copy(f, packet / f.name)
    (packet / "x.jpg").write_bytes(b"\xff\xd8\xff not a jpeg")   # needs the LLM to classify -> offline cache miss
    # bad jpeg still loads as an image data URL, so classification needs the LLM, which is offline here
    with pytest.raises(llm.LLMUnavailable):
        process_packet(packet)
