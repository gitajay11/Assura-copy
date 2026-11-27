"""Hindi patient messages: LLM phrases, guards keep numbers honest, template is the safety net."""
import pytest

from app import explain, llm
from app.config import settings

from test_extract_unit import FakeClient   # reuse the fake Groq client

FACTS = dict(claim_id=1, state="APPROVED", owner="Insurer", pending_action="Approved; settlement being prepared",
             delay_reason="", missing_docs=[], payable=65067, patient_owes=37563, claimed=102630,
             disallowed=[dict(item="Room rent above cap", amount=9000, clause_id="5.1", reason="room rent cap")])


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "llm_cache_dir", str(tmp_path / "c"))
    monkeypatch.setattr(settings, "llm_offline", False)
    yield
    llm.set_client(None)


def reply(text):
    return '{"message": "%s"}' % text


def test_good_hindi_reply_is_used_and_devanagari_digits_are_understood():
    llm.set_client(FakeClient([reply("आपका क्लेम मंज़ूर हुआ। बीमा कंपनी Rs. 65,067 देगी और आप ३७,५६३ रुपये देंगे।")]))
    r = explain.patient_message(FACTS, "hi")
    assert r["source"] == "llm" and "मंज़ूर" in r["text"]


def test_invented_number_falls_back_to_template():
    llm.set_client(FakeClient([reply("बीमा कंपनी Rs. 70,000 देगी और आप Rs. 37,563 देंगे।")]))
    r = explain.patient_message(FACTS, "hi")
    assert r["source"] == "template" and "65,067" in r["text"] and "37,563" in r["text"]


def test_reply_missing_the_payable_figures_is_rejected():
    llm.set_client(FakeClient([reply("आपका क्लेम मंज़ूर हो गया है।")]))
    assert explain.patient_message(FACTS, "hi")["source"] == "template"


def test_llm_failure_and_offline_cache_miss_fall_back():
    llm.set_client(FakeClient([RuntimeError("boom")]), sleep=lambda s: None)
    assert explain.patient_message(FACTS, "hi")["source"] == "template"
    settings.llm_offline = True
    assert explain.patient_message(dict(FACTS, claim_id=2), "hi")["source"] == "template"


def test_english_never_calls_the_llm():
    fc = FakeClient([])
    llm.set_client(fc)
    r = explain.patient_message(FACTS, "en")
    assert r["source"] == "template" and fc.calls == 0 and "Rs. 65,067" in r["text"]


def test_every_state_has_a_template_in_both_languages():
    from app.schemas import ClaimState
    for s in ClaimState:
        for lang in ("en", "hi"):
            assert explain.template(dict(FACTS, state=s.value), lang)
