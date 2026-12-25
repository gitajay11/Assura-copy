"""The words of the patient e-mails in the patient's language. As in the web app, the English text is the key, so a phrase
without a translation simply stays in English. The policy clauses are quoted in their original English wording."""
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Callable

LANGS = ("en", "ta")
CHOICES = dict(en=("en",), ta=("ta",), both=("ta", "en"))   # what a patient can choose; "both" is one mail, Tamil first
MONTHS_TA = dict(Jan="ஜனவரி", Feb="பிப்ரவரி", Mar="மார்ச்", Apr="ஏப்ரல்", May="மே", Jun="ஜூன்", Jul="ஜூலை", Aug="ஆகஸ்ட்",
                 Sep="செப்டம்பர்", Oct="அக்டோபர்", Nov="நவம்பர்", Dec="டிசம்பர்")

# sentences from the rules engine and the tracker that carry numbers or names: (pattern, English template, names of the groups)
PATTERNS = [(re.compile(p), key, names.split()) for p, key, names in [
    (r"^Admission (\S+) is outside the policy period (\S+) to (\S+)\.$", "Admission {adm} is outside the policy period {start} to {end}.", "adm start end"),
    (r"^Only (\d+) days since inception (\S+); (\d+)-day initial wait applies\.$", "Only {days} days since the policy started on {date}; a {wait}-day initial waiting period applies.", "days date wait"),
    (r"^Declared pre-existing condition '(.+?)' appears linked to the diagnosis \(matched '.+?'\)\. Only (\d+) months since inception; (\d+)-month wait applies\.$", "Your declared condition \"{name}\" appears linked to this treatment. Only {months} months have passed; a {wait}-month waiting period applies.", "name months wait"),
    (r"^(.+?) is under a (\d+)-month waiting period; only (\d+) months since inception (\S+)\.$", "{name} has a {wait}-month waiting period; only {months} months have passed since {date}.", "name wait months date"),
    (r"^Diagnosis/procedure matches the (.+?) exclusion \(term '.+?'\)\.$", "This treatment falls under the {name} exclusion.", "name"),
    (r"^(.+?) is not a network hospital; cashless is not available\. Route to reimbursement\.$", "{name} is not a network hospital, so cashless is not available. Claim by reimbursement.", "name"),
    (r"^Same policy, hospital and admission date as earlier claim (\d+)$", "Same policy, hospital and admission date as earlier claim {id}", "id"),
    (r"^Same patient, hospital and admission date as claim (\d+) under another policy$", "Same patient, hospital and admission date as claim {id} under another policy", "id"),
    (r"^Hospital to upload: (.+)$", "Hospital to upload: {names}", "names"),
    (r"^Hospital to answer query: ([\s\S]+)$", "Hospital to answer query: {q}", "q"),
    (r"^Pre-authorization approved: cashless limit ([\d,]+) rupees\. Raise the discharge claim after treatment\.$", "Pre-authorization approved: cashless limit {n} rupees. Raise the discharge claim after treatment.", "n"),
    (r"^Up to (Rs\. [\d,]+) per day$", "Up to {amt} per day", "amt"),
    (r"^(\d+)% from age (\d+)$", "{pct}% from age {age}", "pct age"),
    (r"^(\d+) days$", "{n} days", "n"),
    (r"^(\d+) months$", "{n} months", "n"),
]]


@lru_cache(maxsize=None)
def _words(lang: str) -> dict:
    return json.loads((Path(__file__).parent / "data" / f"mail_{lang}.json").read_text(encoding="utf-8"))


def translator(lang: str) -> Callable[..., str]:
    """T(text, **values): the text in `lang`, with {placeholders} filled after translating."""
    words = _words(lang) if lang in LANGS and lang != "en" else {}

    def fill(s: str, v: dict) -> str:
        return re.sub(r"\{(\w+)\}", lambda m: str(v.get(m[1], m[0])), s)

    def T(text: str, **v) -> str:
        if not words or text in words:
            return fill(words.get(text, text), v)
        for rx, key, names in PATTERNS:
            m = rx.match(text)
            if m and key in words:
                got = dict(zip(names, m.groups()))
                if "names" in got:      # a list of documents: each name is translated
                    got["names"] = ", ".join(words.get(n.capitalize(), n) for n in got["names"].split(", "))
                return fill(words[key], got)
        return fill(text, v)

    return T


def local_date(text: str, lang: str) -> str:
    """'25 Dec 2026, 12:14 PM IST' with the month written in the patient's language."""
    return re.sub(r"\b([A-Z][a-z]{2})\b", lambda m: MONTHS_TA.get(m[1], m[1]), text) if lang == "ta" else text
