"""Patient-facing plain-language messages (English + Hindi).

The LLM only *phrases* facts that the rules engine already decided. Guards:
- every amount in the facts is given to the model verbatim, and the reply is rejected if it omits the
  payable / patient-owes figures or contains a number that is not one of the facts;
- on any failure (LLM down, offline cache miss, bad output) a deterministic template is used instead.
"""
import re
from typing import Optional

from .llm import chat_json

LANGS = {"en": "English", "hi": "Hindi (Devanagari script)"}
_DEVANAGARI = str.maketrans("०१२३४५६७८९", "0123456789")

REASON_HI = {"non-payable": "गैर-भुगतान योग्य मद", "room rent cap": "कमरे के किराए की सीमा",
             "proportionate deduction": "कमरे की सीमा के अनुपात में कटौती", "duplicate": "दोहरा शुल्क",
             "co-pay": "सह-भुगतान", "sub-limit": "प्रक्रिया की उप-सीमा", "sum insured balance": "बीमा राशि समाप्त"}


def _rs(n: float) -> str:
    return f"Rs. {round(n):,}"


# ---------------------------------------------------------------- deterministic templates
def template(facts: dict, lang: str) -> str:
    st, pay, owes = facts["state"], facts.get("payable"), facts.get("patient_owes")
    miss = ", ".join(facts.get("missing_docs", []))
    if lang == "hi":
        parts = {
            "SUBMITTED": "आपका क्लेम हमें मिल गया है।", "DOCS_CHECK": "हम आपके दस्तावेज़ों की जाँच कर रहे हैं।",
            "INCOMPLETE": "कुछ दस्तावेज़ अस्पताल से चाहिए। हमने अस्पताल को बता दिया है।",
            "AWAITING_HOSPITAL": "हम अस्पताल के जवाब का इंतज़ार कर रहे हैं।",
            "AI_REVIEW": "आपके क्लेम की समीक्षा हो रही है।",
            "REVIEWER_QUEUE": "अब बीमा समीक्षक आपका क्लेम देखेंगे।",
            "QUERY_RAISED": "हमने अस्पताल से एक सवाल पूछा है।",
            "APPROVED": "आपका क्लेम मंज़ूर हो गया है।", "SETTLEMENT": "आपके क्लेम का भुगतान हो गया है।",
            "REJECTED": "आपका क्लेम मंज़ूर नहीं हो सका। आप अस्पताल या बीमा कंपनी से पुनर्विचार का अनुरोध कर सकते हैं।",
        }
        msg = parts[st]
        if st in ("APPROVED", "SETTLEMENT") and pay is not None:
            msg += f" बीमा कंपनी अस्पताल को {_rs(pay)} देगी और आपको {_rs(owes)} देना होगा।"
        return msg
    parts = {
        "SUBMITTED": "We have received your claim.", "DOCS_CHECK": "We are checking your documents.",
        "INCOMPLETE": "We need a few more documents from the hospital. We have told them.",
        "AWAITING_HOSPITAL": "We are waiting for the hospital to reply.",
        "AI_REVIEW": "Your claim is being reviewed.", "REVIEWER_QUEUE": "An insurance reviewer will look at your claim next.",
        "QUERY_RAISED": "We have asked the hospital a question.", "APPROVED": "Your claim is approved.",
        "SETTLEMENT": "Your claim is settled.",
        "REJECTED": "Your claim could not be approved. You can ask your hospital or insurer to review this decision.",
    }
    msg = parts[st]
    if st in ("APPROVED", "SETTLEMENT") and pay is not None:
        msg += f" The insurer pays {_rs(pay)} to the hospital and you pay {_rs(owes)}."
    if st in ("INCOMPLETE", "AWAITING_HOSPITAL") and miss:
        msg += f" Missing: {miss}."
    return msg


# ---------------------------------------------------------------- LLM phrasing with guards
def _numbers(text: str) -> set[int]:
    t = text.translate(_DEVANAGARI)
    return {int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", t) if len(x.replace(",", "")) >= 3}


def allowed_numbers(facts: dict) -> set[int]:
    nums = {facts["claim_id"]}
    for k in ("payable", "patient_owes", "claimed"):
        if facts.get(k) is not None:
            nums.add(round(facts[k]))
    nums |= {round(d["amount"]) for d in facts.get("disallowed", [])}
    return nums


def valid(text: str, facts: dict) -> bool:
    if not text or len(text) > 900:
        return False
    got = _numbers(text)
    if not got <= allowed_numbers(facts):
        return False
    must = {round(facts[k]) for k in ("payable", "patient_owes") if facts.get(k) is not None}
    return must <= got


def _prompt(facts: dict, lang: str) -> list[dict]:
    lines = [f"- {d['item']}: Rs. {round(d['amount']):,} ({d['reason']})" for d in facts.get("disallowed", [])]
    body = (f"Claim status: {facts['state']}\nWhat is happening now: {facts['pending_action']}\n"
            f"Waiting on: {facts['owner']}\n"
            + (f"Delay: {facts['delay_reason']}\n" if facts.get("delay_reason") else "")
            + (f"Insurer pays: Rs. {round(facts['payable']):,}\nPatient pays: Rs. {round(facts['patient_owes']):,}\n"
               if facts.get("payable") is not None else "")
            + ("Charges not covered:\n" + "\n".join(lines) if lines else ""))
    system = (f"You write short, calm status messages for a health-insurance patient in India, in {LANGS[lang]}. "
              "Use very simple everyday words, 3 to 5 sentences. Use ONLY the facts given: never invent, change or "
              "round any number, never promise an outcome, never give medical or legal advice. "
              'Reply as JSON: {"message": "..."}.')
    return [{"role": "system", "content": system}, {"role": "user", "content": body}]


def patient_message(facts: dict, lang: str = "en") -> dict:
    """Returns {lang, text, source}. source is 'llm' or 'template'."""
    lang = lang if lang in LANGS else "en"
    if lang != "en":
        try:
            text = str(chat_json(_prompt(facts, lang)).get("message", "")).strip()
            if valid(text, facts):
                return {"lang": lang, "text": text, "source": "llm"}
        except Exception:      # LLM down, rate-limited, offline cache miss, bad JSON...
            pass
    return {"lang": lang, "text": template(facts, lang), "source": "template"}


def patient_facts(row, decision: dict) -> dict:
    bd = (decision.get("decision") or {}).get("breakdown")
    decided = row.state in ("APPROVED", "SETTLEMENT") and bd
    return dict(claim_id=row.id, state=row.state, owner=row.owner, pending_action=row.pending_action,
                delay_reason="", missing_docs=decision.get("missing_docs", []),
                payable=bd["payable"] if decided else None, patient_owes=bd["patient_owes"] if decided else None,
                claimed=bd["claimed"] if decided else None, disallowed=bd["disallowed"] if decided else [])
