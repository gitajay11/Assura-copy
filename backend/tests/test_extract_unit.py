"""Offline unit tests for the LLM wrapper, classification, extraction validation and merge. No network."""
import json
from types import SimpleNamespace

import pytest

from app import llm
from app.config import settings
from app.extract import classify as cls
from app.extract.extract import extract_doc, to_date, to_num
from app.extract.ingest import Source, load
from app.extract.pipeline import merge
from app.schemas import DocType
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P07 = ROOT / "data" / "packets" / "p07_room_rent_over_cap"
P15 = ROOT / "data" / "packets" / "p15_scanned_low_quality_bill"


class FakeClient:
    """Mimics groq.Groq().chat.completions.create"""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls += 1
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=r))])


class HTTPErr(Exception):
    def __init__(self, code, msg="err", retry_after=None):
        super().__init__(msg)
        self.status_code = code
        self.response = SimpleNamespace(headers={"retry-after": str(retry_after)} if retry_after else {})


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "llm_cache_dir", str(tmp_path / "cache"))
    monkeypatch.setattr(settings, "llm_offline", False)
    yield
    llm.set_client(None)


# ------------------------------------------------------------------ llm wrapper
def test_cache_hit_avoids_second_call():
    fc = FakeClient(['{"a": 1}'])
    llm.set_client(fc)
    msgs = [{"role": "user", "content": "hi"}]
    assert llm.chat_json(msgs) == {"a": 1}
    assert llm.chat_json(msgs) == {"a": 1}
    assert fc.calls == 1


def test_offline_cache_miss_raises():
    settings.llm_offline = True
    with pytest.raises(llm.LLMUnavailable):
        llm.chat_json([{"role": "user", "content": "never cached"}])


def test_retries_on_429_with_retry_after_then_succeeds():
    slept = []
    fc = FakeClient([HTTPErr(429, "rate", retry_after=3), '```json\n{"ok": true}\n```'])
    llm.set_client(fc, sleep=slept.append)
    assert llm.chat_json([{"role": "user", "content": "x"}]) == {"ok": True}
    assert slept == [3.0]


def test_daily_quota_switches_to_fallback_model():
    fc = FakeClient([HTTPErr(429, "Rate limit reached ... tokens per day (TPD)"), '{"ok": 1}'])
    llm.set_client(fc, sleep=lambda s: None)
    assert llm.chat_json([{"role": "user", "content": "q"}]) == {"ok": 1}
    assert fc.calls == 2


def test_non_retryable_error_is_raised():
    llm.set_client(FakeClient([HTTPErr(401, "bad key")]), sleep=lambda s: None)
    with pytest.raises(HTTPErr):
        llm.chat_json([{"role": "user", "content": "x"}])


def test_missing_key_is_clear_error(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "")
    llm.set_client(None)
    with pytest.raises(llm.LLMUnavailable, match="GROQ_API_KEY"):
        llm.chat_json([{"role": "user", "content": "x"}])


# ------------------------------------------------------------------ ingest + classify
def test_ingest_text_pdf_and_scan():
    assert "Rohan Mehta" in load(P07 / "bill.pdf").text
    scan = load(P15 / "bill_scan.jpg")
    assert scan.is_scan and scan.images[0].startswith("data:image/jpeg;base64,")


def test_heuristic_classifies_all_packet_pdfs_without_llm():
    expect = {"bill.pdf": DocType.BILL, "discharge_summary.pdf": DocType.DISCHARGE_SUMMARY,
              "preauth_form.pdf": DocType.PREAUTH_FORM, "id_proof.pdf": DocType.ID_PROOF}
    for folder in ROOT.joinpath("data", "packets").glob("p*"):
        for name, dt in expect.items():
            f = folder / name
            if f.exists():
                got, _ = cls.heuristic(load(f).text)
                assert got == dt, f"{folder.name}/{name}"


# ------------------------------------------------------------------ extraction validation
def _bill_reply(**over):
    snip = "Rohan Mehta"
    f = {k: {"value": None, "confidence": 0.9, "snippet": ""} for k in
         ["patient_age", "policy_no", "hospital", "bill_no", "admission_date", "discharge_date", "room_type",
          "room_rent_per_day"]}
    f["patient_name"] = {"value": "Rohan Mehta", "confidence": 0.95, "snippet": snip}
    f["bill_total"] = {"value": "Rs. 102,630", "confidence": 0.95, "snippet": "102,630"}
    f.update(over.get("fields", {}))
    return json.dumps({"fields": f, "bill_lines": over.get("lines", [
        {"description": "Room rent", "category": "room", "date": "12/10/2026", "qty": 3, "unit_price": 8000, "amount": 24000},
        {"description": "Weird", "category": "nonsense", "qty": 1, "unit_price": 100, "amount": 100}])})


def test_extract_verifies_snippets_and_flags_arithmetic():
    llm.set_client(FakeClient([_bill_reply(fields={
        "hospital": {"value": "Imaginary Hospital, Mars", "confidence": 0.9, "snippet": "THIS TEXT IS NOT IN THE DOC"},
        "bill_no": {"value": "BL/2026", "confidence": 0.9, "snippet": "Bill No paraphrased"}})]))
    d = extract_doc(load(P07 / "bill.pdf"), DocType.BILL)
    assert d.fields["patient_name"].confidence == 0.95            # verbatim snippet found
    assert d.fields["hospital"].confidence == pytest.approx(0.9 * 0.6)  # hallucination guard
    assert d.fields["bill_no"].confidence == pytest.approx(0.9 * 0.9)   # value real, quote loose
    assert d.fields["bill_total"].value == 102630.0               # "Rs. 102,630" coerced
    assert d.fields["bill_total"].confidence == pytest.approx(0.95 * 0.7)  # sum of lines != total
    assert d.bill_lines[0].date == "2026-10-12"                   # dd/mm/yyyy normalised
    assert d.bill_lines[1].category == "other"                    # invalid category coerced
    assert any("snippet not found" in n for n in d.notes)


def test_scan_penalty_applied_to_vision_docs():
    llm.set_client(FakeClient([_bill_reply()]))
    d = extract_doc(load(P15 / "bill_scan.jpg"), DocType.BILL)
    assert d.method == "vision"
    assert d.fields["patient_name"].confidence == pytest.approx(0.75)   # min(0.95*0.8, cap 0.75)
    assert max(f.confidence for f in d.fields.values()) <= 0.75


def test_coercion_helpers():
    assert to_num("Rs. 1,250.50") == 1250.5 and to_num(None) is None and to_num("n/a") is None
    assert to_date("5/3/2026") == "2026-03-05" and to_date("2026-03-05") == "2026-03-05"


# ------------------------------------------------------------------ merge
def _doc(dt, **vals):
    from app.schemas import DocExtraction, ExtractedField
    return DocExtraction(doc_type=dt, source_file=f"{dt.value}.pdf", fields={
        k: ExtractedField(name=k, value=v, confidence=0.9, source_doc=dt.value) for k, v in vals.items()})


def test_merge_detects_conflict_and_majority_wins():
    docs = {
        "bill": _doc(DocType.BILL, patient_name="Rakesh Kumar Sharma", patient_age=39, policy_no="P1"),
        "discharge_summary": _doc(DocType.DISCHARGE_SUMMARY, patient_name="Rajesh Kumar Sharma", patient_age=42, policy_no="P1"),
        "id_proof": _doc(DocType.ID_PROOF, patient_name="Rajesh Kumar Sharma"),
    }
    pe = merge(docs)
    assert {c.field for c in pe.conflicts} == {"patient_name", "patient_age"}
    assert pe.claim.patient_name == "Rajesh Kumar Sharma"
    name_f = next(f for f in pe.claim.fields if f.name == "patient_name")
    assert name_f.confidence == pytest.approx(0.9 * 0.7)          # conflict penalty
    pol = next(f for f in pe.claim.fields if f.name == "policy_no")
    assert pol.confidence == 0.9 and not [c for c in pe.conflicts if c.field == "policy_no"]


def test_merge_single_source_penalty_and_age_from_dob():
    pe = merge({"discharge_summary": _doc(DocType.DISCHARGE_SUMMARY, patient_name="A B",
                                          patient_dob="1990-03-08", admission_date="2026-10-12")})
    assert next(f for f in pe.claim.fields if f.name == "patient_name").confidence == pytest.approx(0.9 * 0.95)
    assert pe.claim.patient_age == 36
