"""The words of the patient e-mails in the patient's language. As in the web app, the English text is the key, so a phrase
without a translation simply stays in English. The policy clauses are quoted in their original English wording."""
import json
import re
from datetime import date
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


# the same sentences in the plain English that "Draft from findings" writes, so a drafted note is recognised again
_HOLE = re.compile(r"\\{(\w+)\\}")
PLAIN = [(re.compile("^" + _HOLE.sub(r"(?P<\1>.+?)", re.escape(key)) + "$"), key) for _, key, _ in PATTERNS if key.endswith(".")]


def note_text(note: str, lang: str) -> str:
    """The reviewer's note in the patient's language. Sentences drafted from the findings are known and get translated;
    whatever the reviewer wrote in their own words is never changed."""
    words, T = _words(lang) if lang != "en" else {}, translator(lang)

    def one(s: str) -> str:
        for rx, key, names in [(rx, key, list(rx.groupindex)) for rx, key in PLAIN] + PATTERNS:
            m = rx.match(s)
            if m and key in words and not any(". " in g for g in m.groups()):      # a name never runs over two sentences
                return local_date(T(key, **dict(zip(names, m.groups()))), lang)
        return s

    def line(s: str) -> str:
        said = one(s)
        return said if said != s else " ".join(one(x) for x in re.split(r"(?<=\.) (?=[A-Z])", s))

    return "\n".join(line(x) for x in note.split("\n")) if words else note


def nice_dates(text: str, lang: str) -> str:
    """Every 2026-12-26 in a mail as 26 Dec 2026, like the other dates in it."""
    def one(m: re.Match) -> str:
        try:
            return local_date(date.fromisoformat(m[0]).strftime("%d %b %Y"), lang)
        except ValueError:
            return m[0]
    return re.sub(r"(?<![\w-])\d{4}-\d{2}-\d{2}(?![\w-])", one, text)


def local_date(text: str, lang: str) -> str:
    """'25 Dec 2026, 12:14 PM IST' with the month written in the patient's language."""
    return re.sub(r"\b([A-Z][a-z]{2})\b", lambda m: MONTHS_TA.get(m[1], m[1]), text) if lang == "ta" else text
