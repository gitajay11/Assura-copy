"""Structured extraction: the LLM reads, deterministic code validates.

Every field comes back as {value, confidence, snippet}. We then verify the snippet really occurs in the
document text (hallucination guard), penalise scans, and sanity-check bill arithmetic.
"""
import re
from typing import Any, Optional

from ..config import settings
from ..llm import chat_json
from ..schemas import BillLine, DocExtraction, DocType, ExtractedField
from .ingest import Source

SCAN_PENALTY = 0.8        # multiplicative, applied to every field read from an image/scan
SCAN_CAP = 0.75           # ...and capped: scan-read values are never auto-ready (routing threshold is 0.80)
LOOSE_QUOTE_PENALTY = 0.9 # quote not verbatim, but the value itself occurs in the text layer
UNVERIFIED_PENALTY = 0.6  # neither quote nor value found in the text layer
ARITH_PENALTY = 0.7       # bill_total != sum of lines

LINE_CATEGORIES = ["room", "nursing", "doctor_fee", "procedure", "implant", "pharmacy", "lab",
                   "consumable", "admin", "other"]

# field -> (type, description). type: str | date | int | num
FIELDS: dict[DocType, dict[str, tuple[str, str]]] = {
    DocType.BILL: {
        "patient_name": ("str", "patient full name as printed"),
        "patient_age": ("int", "patient age in years as printed"),
        "policy_no": ("str", "insurance policy number"),
        "hospital": ("str", "hospital name"),
        "bill_no": ("str", "bill number"),
        "admission_date": ("date", "date of admission"),
        "discharge_date": ("date", "date of discharge"),
        "room_type": ("str", "room category e.g. general / semi-private / private / ICU"),
        "room_rent_per_day": ("num", "per-day rate of the room rent line"),
        "bill_total": ("num", "the grand total printed on the bill"),
    },
    DocType.DISCHARGE_SUMMARY: {
        "patient_name": ("str", "patient full name"),
        "patient_dob": ("date", "date of birth"),
        "patient_age": ("int", "age in years"),
        "policy_no": ("str", "insurance policy number"),
        "hospital": ("str", "hospital name"),
        "diagnosis": ("str", "primary diagnosis, verbatim"),
        "procedure": ("str", "procedure / treatment, verbatim"),
        "admission_date": ("date", "date of admission"),
        "discharge_date": ("date", "date of discharge"),
        "length_of_stay": ("int", "length of stay in nights/days as stated"),
        "los_justification": ("str", "ONLY text explaining a complication or reason the stay was longer than "
                                     "usual (e.g. fever, infection, abscess). null if the course is simply "
                                     "uneventful or no reason is given"),
    },
    DocType.PREAUTH_FORM: {
        "patient_name": ("str", "patient full name"),
        "patient_dob": ("date", "date of birth"),
        "policy_no": ("str", "insurance policy number"),
        "hospital": ("str", "hospital name"),
        "diagnosis": ("str", "diagnosis, verbatim"),
        "procedure": ("str", "planned procedure, verbatim"),
        "admission_date": ("date", "planned admission date"),
        "estimated_cost": ("num", "estimated cost in rupees"),
    },
    DocType.ID_PROOF: {
        "patient_name": ("str", "name on the ID"),
        "patient_dob": ("date", "date of birth"),
        "id_number": ("str", "ID number as printed"),
    },
    # supporting clinical documents and the policy schedule (added after the first four; their prompts are separate)
    DocType.PRESCRIPTION: {
        "patient_name": ("str", "patient full name"),
        "doctor_name": ("str", "prescribing doctor"),
        "date": ("date", "date of the prescription"),
        "diagnosis": ("str", "diagnosis or complaint written on the prescription, verbatim"),
    },
    DocType.LAB_REPORT: {
        "patient_name": ("str", "patient full name"),
        "report_date": ("date", "date of the report"),
        "lab_name": ("str", "laboratory or hospital that issued the report"),
        "impression": ("str", "the impression / conclusion / interpretation written on the report, verbatim"),
    },
    DocType.POLICY: {
        "policy_no": ("str", "insurance policy number"),
        "holder_name": ("str", "policy holder / insured member name"),
        "plan": ("str", "plan or product name"),
        "insurer": ("str", "insurance company name"),
        "period_start": ("date", "policy period start date"),
        "period_end": ("date", "policy period end date"),
        "sum_insured": ("num", "sum insured in rupees"),
    },
}

# docs that also carry a list of rows: (json key, row shape, help text). The bill's lines are handled separately.
LIST_DOCS: dict[DocType, tuple[str, str, str]] = {
    DocType.PRESCRIPTION: (
        "medications", '{"name": "", "dose": "", "frequency": ""}',
        "medications: one object per prescribed drug, in order, exactly as written (brand or generic name, dose, "
        "frequency). Handwriting may be untidy: read it as carefully as you can and lower the confidence if unsure."),
    DocType.LAB_REPORT: (
        "tests", '{"name": "", "value": "", "unit": "", "flag": ""}',
        "tests: one object per test result row (test name, result value, unit, and flag such as high/low/normal "
        "if printed)."),
}

SYSTEM = (
    "You extract structured data from hospital and insurance documents for a claims system. "
    "Return ONLY a JSON object. Rules: (1) Copy what the document says, even if it looks wrong or inconsistent; "
    "never correct, infer or guess. (2) If a value is absent, use null. (3) Dates as YYYY-MM-DD. "
    "(4) Numbers as plain numbers without commas or currency symbols. "
    "(5) For every field give: value, confidence (0-1; be honest, lower if blurry, ambiguous or hard to read) and "
    "snippet (a short exact quote copied verbatim from the document that supports the value; empty if null)."
)

LINE_HELP = (
    "bill_lines: one object per bill row, in order, INCLUDING repeated rows (never merge or drop duplicates). "
    "Each: {description, category, date, qty, unit_price, amount}. category must be one of: "
    "room (room rent/bed), nursing, doctor_fee (surgeon, anaesthesia, physician visit fees), "
    "procedure (operation theatre and procedure/package charges), implant (lens, stent, prosthesis), "
    "pharmacy (drugs, injections, IV fluids, eye drops), lab (tests, imaging), "
    "consumable (gloves, masks, disposables), admin (registration, service, admission charges), other."
)


def _schema_text(doc_type: DocType) -> str:
    fields = FIELDS[doc_type]
    lines = [f'  "{n}": {{"value": <{t}>, "confidence": <0-1>, "snippet": "<verbatim quote>"}}  // {d}'
             for n, (t, d) in fields.items()]
    body = '{\n "fields": {\n' + ",\n".join(lines) + "\n }"
    if doc_type == DocType.BILL:
        body += ',\n "bill_lines": [ {"description": "", "category": "", "date": "", "qty": 0, '
        body += '"unit_price": 0, "amount": 0} ]'
    elif doc_type in LIST_DOCS:
        key, shape, _ = LIST_DOCS[doc_type]
        body += f',\n "{key}": [ {shape} ]'
    return body + "\n}"


def build_messages(doc_type: DocType, src: Source) -> tuple[list[dict], bool]:
    help_text = LINE_HELP if doc_type == DocType.BILL else LIST_DOCS[doc_type][2] if doc_type in LIST_DOCS else ""
    instr = (f"Document type: {doc_type.value}.\nReturn JSON in exactly this shape:\n{_schema_text(doc_type)}\n"
             + help_text)
    if src.text:
        return [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"{instr}\n\nDOCUMENT TEXT:\n{src.text}"}], False
    content: list[dict] = [{"type": "text", "text": f"{SYSTEM}\n\n{instr}\n\nThe document is in the image(s)."}]
    content += [{"type": "image_url", "image_url": {"url": u}} for u in src.images]
    return [{"role": "user", "content": content}], True


# ---------------------------------------------------------------- coercion
def to_num(v: Any) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"-?\d[\d,]*\.?\d*", str(v))
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


def to_date(v: Any) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s
    m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", s)
    if m:
        d, mo, y = m.groups()
        return f"{y}-{int(mo):02d}-{int(d):02d}"
    return s  # leave as-is; downstream treats unparseable dates as low quality


def coerce(kind: str, v: Any) -> Any:
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if kind == "num":
        return to_num(v)
    if kind == "int":
        n = to_num(v)
        return int(round(n)) if n is not None else None
    if kind == "date":
        return to_date(v)
    return str(v).strip()


def _norm(s: str) -> str:
    return re.sub(r"[\s,]+", "", s.lower())


def _value_in_text(value: Any, text_norm: str) -> bool:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return _norm(str(value)) in text_norm


def _clamp(c: Any) -> float:
    n = to_num(c)
    return 0.5 if n is None else max(0.0, min(1.0, n))


def _parse_lines(raw: Any) -> list[BillLine]:
    out = []
    for r in raw if isinstance(raw, list) else []:
        if not isinstance(r, dict) or not r.get("description"):
            continue
        qty = to_num(r.get("qty")) or 1.0
        unit = to_num(r.get("unit_price")) or 0.0
        amt = to_num(r.get("amount"))
        cat = str(r.get("category") or "other").strip().lower()
        out.append(BillLine(description=str(r["description"]).strip(),
                            category=cat if cat in LINE_CATEGORIES else "other",
                            date=to_date(r.get("date")), qty=qty, unit_price=unit,
                            amount=amt if amt is not None else qty * unit))
    return out


# ---------------------------------------------------------------- main
def extract_doc(src: Source, doc_type: DocType, classified_by: str = "heuristic") -> DocExtraction:
    messages, vision = build_messages(doc_type, src)
    out = chat_json(messages, vision=vision)
    raw_fields = out.get("fields", out) if isinstance(out, dict) else {}
    notes: list[str] = []
    fields: dict[str, ExtractedField] = {}
    text_norm = _norm(src.text) if src.text else ""

    for name, (kind, _) in FIELDS[doc_type].items():
        r = raw_fields.get(name)
        if isinstance(r, dict):
            value, conf, snip = r.get("value"), _clamp(r.get("confidence")), (r.get("snippet") or "").strip()
        else:  # model returned a bare value
            value, conf, snip = r, 0.5, ""
        value = coerce(kind, value)
        if value is not None:
            if src.text:
                if snip and _norm(snip) in text_norm:
                    pass                                   # verbatim quote found: full confidence
                elif _value_in_text(value, text_norm):
                    conf *= LOOSE_QUOTE_PENALTY            # value is real, quote is paraphrased
                    notes.append(f"{name}: quote paraphrased (value found in text)")
                else:
                    conf *= UNVERIFIED_PENALTY             # neither quote nor value in the document
                    notes.append(f"{name}: value/snippet not found in document text")
            else:
                conf = min(conf * SCAN_PENALTY, SCAN_CAP)
        else:
            conf = min(conf, 0.5)  # confidently-absent is still not usable evidence
        fields[name] = ExtractedField(name=name, value=value, confidence=round(conf, 3),
                                      source_doc=doc_type.value, source_snippet=snip or None)

    lines: list[BillLine] = []
    if doc_type == DocType.BILL:
        lines = _parse_lines(out.get("bill_lines"))
        for l in lines:
            if abs(l.amount - l.qty * l.unit_price) > 1:
                notes.append(f"line '{l.description}': amount {l.amount} != qty*rate {l.qty * l.unit_price}")
        total = fields["bill_total"]
        s = sum(l.amount for l in lines)
        if total.value is not None and lines and abs(s - total.value) > 1:
            total.confidence = round(total.confidence * ARITH_PENALTY, 3)
            notes.append(f"bill_total {total.value} != sum of lines {s}")

    items: list[dict] = []
    if doc_type in LIST_DOCS:
        for r in out.get(LIST_DOCS[doc_type][0]) or []:
            if isinstance(r, dict) and str(r.get("name") or "").strip():
                items.append({k: ("" if v is None else str(v).strip()) for k, v in r.items()})

    return DocExtraction(doc_type=doc_type, source_file=src.path.name, method="vision" if vision else "text",
                         classified_by=classified_by, fields=fields, bill_lines=lines, items=items, notes=notes,
                         text=src.text[:8000] if src.text else "")
