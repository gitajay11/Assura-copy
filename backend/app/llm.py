"""Single entry point for every LLM call: disk cache by content hash, retry/backoff, offline mode.

Rule: nothing else in the app imports `groq`. Tests inject a fake via `set_client`.
"""
import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Optional

import httpx

from .config import settings


class LLMUnavailable(RuntimeError):
    """Cache miss while offline, or no API key configured."""


_client: Any = None
_sleep: Callable[[float], None] = time.sleep
stats = {"calls": 0, "cache_hits": 0, "retries": 0, "fallbacks": 0}


def set_client(client: Any, sleep: Optional[Callable[[float], None]] = None) -> None:
    """Inject a fake client (tests). Pass None to reset."""
    global _client, _sleep
    _client = client
    _sleep = sleep or time.sleep


def _get_client() -> Any:
    global _client
    if _client is None:
        if not settings.groq_api_key:
            raise LLMUnavailable("GROQ_API_KEY is not set in backend/.env")
        from groq import Groq

        _client = Groq(api_key=settings.groq_api_key, max_retries=0)
    return _client


def cache_key(model: str, messages: list[dict]) -> str:
    blob = json.dumps({"model": model, "messages": messages}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _cache_file(key: str) -> Path:
    return Path(settings.llm_cache_dir) / f"{key}.json"


def parse_json(text: str) -> dict:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", t, re.S)  # last resort: outermost braces
        if not m:
            raise
        return json.loads(m.group(0))


def _retry_after(exc: Exception) -> Optional[float]:
    resp = getattr(exc, "response", None)
    try:
        v = resp.headers.get("retry-after") if resp is not None else None
        return float(v) if v else None
    except (TypeError, ValueError, AttributeError):
        return None


def _status(exc: Exception) -> Optional[int]:
    return getattr(exc, "status_code", None)


def _is_daily_quota(exc: Exception) -> bool:
    return "per day" in str(exc).lower() or "tokens per day" in str(exc).lower()


def _is_per_minute(exc: Exception) -> bool:
    return "per minute" in str(exc).lower()


def _try_again_in(exc: Exception) -> Optional[float]:
    """Groq sometimes says 'Please try again in 1m2.5s' / '7.5s' in the message body."""
    m = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", str(exc))
    return (int(m.group(1) or 0) * 60 + float(m.group(2))) if m else None


def backoff_seconds(exc: Exception, attempt: int) -> float:
    """Per-minute limits (TPM/OTPM) only reset when the minute rolls over, so waiting 1-16 s is pointless:
    wait at least 15 s and grow by 15 s per attempt (capped at 65 s). Other errors keep short exponential backoff."""
    hinted = _retry_after(exc) or 0
    if _status(exc) == 429 and _is_per_minute(exc):
        return min(max(hinted, _try_again_in(exc) or 0, 15 * (attempt + 1)), 65)
    return hinted or min(2 ** attempt, 30)


VISION_MIN_ATTEMPTS = 8   # image calls hit the tightest free-tier limit (1000 output tokens/min on the vision model)


def chat_json(messages: list[dict], *, vision: bool = False, model: Optional[str] = None,
              max_attempts: int = 6) -> dict:
    """Return the model's JSON answer as a dict. Cached forever by (model, messages)."""
    if vision:
        max_attempts = max(max_attempts, VISION_MIN_ATTEMPTS)
    model = model or (settings.groq_vision_model if vision else settings.groq_text_model)
    key = cache_key(model, messages)
    f = _cache_file(key)
    if f.exists():
        stats["cache_hits"] += 1
        return json.loads(f.read_text(encoding="utf-8"))["response"]

    if settings.llm_offline:
        raise LLMUnavailable(f"offline and not cached (model={model}, key={key[:12]})")

    client = _get_client()
    used = model
    last: Optional[Exception] = None
    for attempt in range(max_attempts):
        try:
            stats["calls"] += 1
            extra = {"reasoning_effort": "low"} if used.startswith("openai/gpt-oss") else {}
            r = client.chat.completions.create(
                model=used, messages=messages, temperature=0,
                response_format={"type": "json_object"}, **extra)
            raw = r.choices[0].message.content or ""
            data = parse_json(raw)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"model_requested": model, "model_used": used, "response": data},
                                    ensure_ascii=False, indent=1), encoding="utf-8")
            return data
        except json.JSONDecodeError as e:  # malformed JSON: just retry
            last = e
            stats["retries"] += 1
            continue
        except Exception as e:  # noqa: BLE001 - SDK exception classes vary by version
            last = e
            code = _status(e)
            retryable = code in (429, 500, 502, 503, 504) or code is None
            if not retryable:
                raise
            if code == 429 and _is_daily_quota(e) and used == model and not vision \
                    and settings.groq_fallback_model and settings.groq_fallback_model != model:
                used = settings.groq_fallback_model  # daily quota gone: switch model, retry now
                stats["fallbacks"] += 1
                continue
            stats["retries"] += 1
            _sleep(backoff_seconds(e, attempt))
    raise LLMUnavailable(f"LLM failed after {max_attempts} attempts: {last}")


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


def _ask_groq(model: str, messages: list[dict], timeout: float) -> str:
    extra = {"reasoning_effort": "low"} if model.startswith("openai/gpt-oss") else {}
    r = _get_client().chat.completions.create(model=model, messages=messages, temperature=0, timeout=timeout,
                                              max_completion_tokens=1000, response_format={"type": "json_object"}, **extra)
    return r.choices[0].message.content or ""


def _ask_gemini(model: str, messages: list[dict], timeout: float) -> str:
    """Google's OpenAI-style endpoint. The prompt itself asks for JSON; parse_json copes with a fenced reply."""
    r = httpx.post(GEMINI_URL, headers={"Authorization": f"Bearer {settings.gemini_api_key}"}, timeout=timeout,
                   json=dict(model=model, messages=messages, reasoning_effort=settings.gemini_effort))
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"] or ""


def chat_json_fast(messages: list[dict], timeout: float = 6) -> dict:
    """For a person waiting on screen: never sleeps. If the model is rate limited, slow or returns broken JSON, the next
    one answers instead: Gemini (when it has a key), then Groq's smaller model. Each has its own limit. If none can, LLMUnavailable, so the caller can fall back."""
    model = settings.groq_text_model
    f = _cache_file(cache_key(model, messages))
    if f.exists():
        stats["cache_hits"] += 1
        return json.loads(f.read_text(encoding="utf-8"))["response"]
    if settings.llm_offline:
        raise LLMUnavailable(f"offline and not cached (model={model})")
    last: Optional[Exception] = None
    order = [(_ask_groq, model), (_ask_gemini, settings.gemini_api_key and settings.gemini_model), (_ask_groq, settings.groq_fallback_model)]
    for ask, used in dict.fromkeys(x for x in order if x[1]):
        try:
            stats["calls"] += 1
            data = parse_json(ask(used, messages, timeout))
            if not isinstance(data, dict):
                raise ValueError("the reply is not a JSON object")
            if used == model:       # keep only the main model's answers, so a stand-in's reply is not reused later
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps({"model_requested": model, "model_used": used, "response": data},
                                        ensure_ascii=False, indent=1), encoding="utf-8")
            return data
        except Exception as e:  # noqa: BLE001 - SDK exception classes vary by version
            last = e
            stats["fallbacks"] += 1
    raise LLMUnavailable(f"no text model could answer right now: {last}")


def transcribe(audio: bytes, filename: str = "speech.webm", language: Optional[str] = None, max_attempts: int = 3,
               model: Optional[str] = None, prompt: str = "") -> str:
    """Speech to text with Groq Whisper. Cached by the audio's content hash like every other LLM call."""
    model = model or settings.groq_stt_model
    key = hashlib.sha256(model.encode() + b"|" + (language or "").encode() + b"|" + prompt.encode() + b"|" + audio).hexdigest()
    f = _cache_file(key)
    if f.exists():
        stats["cache_hits"] += 1
        return json.loads(f.read_text(encoding="utf-8"))["text"]
    if settings.llm_offline:
        raise LLMUnavailable(f"offline and not cached (model={model}, key={key[:12]})")
    client = _get_client()
    last: Optional[Exception] = None
    for attempt in range(max_attempts):
        try:
            stats["calls"] += 1
            kw = {"language": language} if language else {}
            if prompt:
                kw["prompt"] = prompt
            r = client.audio.transcriptions.create(file=(filename, audio), model=model, response_format="json", temperature=0, **kw)
            text = (getattr(r, "text", None) or "").strip()
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"model": model, "text": text}, ensure_ascii=False), encoding="utf-8")
            return text
        except Exception as e:  # noqa: BLE001
            last = e
            code = _status(e)
            if code not in (429, 500, 502, 503, 504) and code is not None:
                raise
            stats["retries"] += 1
            _sleep(min(backoff_seconds(e, attempt), 20))
    raise LLMUnavailable(f"transcription failed after {max_attempts} attempts: {last}")
