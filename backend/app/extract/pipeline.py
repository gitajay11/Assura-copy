"""Process a claim packet folder: classify -> extract each doc -> merge into one canonical Claim."""
import re
from collections import Counter
from pathlib import Path
from typing import Any

from ..llm import LLMUnavailable
from ..schemas import Claim, DocExtraction, DocType, ExtractedField, FieldConflict, PacketExtraction
from .classify import classify
from .extract import FIELDS, extract_doc
from .ingest import load
from ..engine.util import age_on

SUPPORTED = {".pdf", ".jpg", ".jpeg", ".png"}
CONFLICT_PENALTY = 0.7
SINGLE_SOURCE_PENALTY = 0.95

# Fields compared across documents (diagnosis/procedure legitimately differ in wording, so excluded)
COMPARE = ["patient_name", "patient_age", "patient_dob", "policy_no", "hospital", "admission_date", "discharge_date"]
IDENTITY = ["patient_name", "patient_dob", "policy_no", "hospital", "admission_date"]
# Tie-break order when documents disagree evenly
PRIORITY = [DocType.ID_PROOF, DocType.DISCHARGE_SUMMARY, DocType.PREAUTH_FORM, DocType.BILL]
CLAIM_SCALARS = ["patient_name", "patient_dob", "patient_age", "policy_no", "hospital", "diagnosis", "procedure",
                 "admission_date", "discharge_date", "room_type", "room_rent_per_day", "bill_total",
                 "estimated_cost", "los_justification"]
CLINICAL_DOCS = (DocType.DISCHARGE_SUMMARY, DocType.PRESCRIPTION, DocType.LAB_REPORT)


def _norm(v: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(v).lower())


def age_conflict(docs: dict[str, DocExtraction], values: dict[str, Any]) -> "FieldConflict | None":
    """An age written on a document must agree with the date of birth: it is the age on the day of admission (or of
    discharge). A handwritten 31 read as 37 is caught here, because the model is as confident about a wrong digit as
    about a right one. Returns the disagreement, or None when the ages fit (or there is nothing to compare)."""
    ok = {age_on(values.get("patient_dob"), values.get(k)) for k in ("admission_date", "discharge_date")} - {None}
    printed = {t: d.fields["patient_age"].value for t, d in docs.items()
               if "patient_age" in d.fields and d.fields["patient_age"].value is not None}
    if not ok or not printed or all(v in ok for v in printed.values()):
        return None
    return FieldConflict(field="patient_age", values={**printed, "age from date of birth": min(ok)})


def process_packet(folder: str | Path) -> PacketExtraction:
    docs: dict[str, DocExtraction] = {}
    failed: list[dict] = []
    for f in sorted(Path(folder).iterdir()):
        if f.suffix.lower() not in SUPPORTED:
            continue
        try:
            src = load(f)
            dt, how = classify(src)
            if dt == DocType.OTHER:
                continue
            if dt not in FIELDS:  # policy/prescription/lab/other: no extractor yet
                continue
            key = dt.value if dt.value not in docs else f"{dt.value}_{f.stem}"
            docs[key] = extract_doc(src, dt, how)
        except LLMUnavailable:
            raise   # an outage is temporary: the claim must be retried, not blamed on the hospital's file
        except Exception as e:  # noqa: BLE001 - corrupt/unsupported file: skip it, report it, keep the claim alive
            failed.append({"file": f.name, "reason": f"{type(e).__name__}: {str(e)[:120]}"})
    pe = merge(docs)
    pe.failed_files = failed
    return pe


def merge(docs: dict[str, DocExtraction]) -> PacketExtraction:
    by_type = {d.doc_type: d for d in docs.values()}  # first doc of each type
    conflicts: list[FieldConflict] = []
    conflicted: set[str] = set()

    for name in COMPARE:
        vals = {t.value: d.fields[name].value for t, d in by_type.items()
                if name in d.fields and d.fields[name].value is not None}
        if len({_norm(v) for v in vals.values()}) > 1:
            conflicts.append(FieldConflict(field=name, values=vals))
            conflicted.add(name)

    claim_fields: list[ExtractedField] = []
    values: dict[str, Any] = {}
    dob_dates = {n: next((d.fields[n].value for d in by_type.values() if n in d.fields and d.fields[n].value), None)
                 for n in ("patient_dob", "admission_date", "discharge_date")}
    ac = age_conflict(docs, dob_dates)
    if ac and not any(c.field == "patient_age" for c in conflicts):
        conflicts.append(ac)
        conflicted.add("patient_age")
    for name in CLAIM_SCALARS:
        cands = [(t, d.fields[name]) for t, d in by_type.items()
                 if name in d.fields and d.fields[name].value is not None]
        if not cands:
            continue
        votes = Counter(_norm(f.value) for _, f in cands)
        top = max(votes.values())
        winners = [(t, f) for t, f in cands if votes[_norm(f.value)] == top]
        winners.sort(key=lambda tf: PRIORITY.index(tf[0]) if tf[0] in PRIORITY else 99)
        _, best = winners[0]
        conf = best.confidence
        if name in conflicted:
            conf *= CONFLICT_PENALTY
        elif name in IDENTITY and len(cands) == 1:
            conf *= SINGLE_SOURCE_PENALTY
        claim_fields.append(best.model_copy(update={"confidence": round(conf, 3)}))
        values[name] = best.value

    if "patient_age" not in values and values.get("patient_dob") and values.get("admission_date"):
        try:
            b, a = values["patient_dob"], values["admission_date"]
            values["patient_age"] = int(a[:4]) - int(b[:4]) - ((int(a[5:7]), int(a[8:10])) < (int(b[5:7]), int(b[8:10])))
        except (ValueError, IndexError):
            pass

    bill = by_type.get(DocType.BILL)
    meds = [i["name"] for d in docs.values() if d.doc_type == DocType.PRESCRIPTION for i in d.items]
    tests = [i["name"] for d in docs.values() if d.doc_type == DocType.LAB_REPORT for i in d.items]
    claim = Claim(**values, bill_lines=bill.bill_lines if bill else [], medications=meds, lab_tests=tests,
                  clinical_evidence=clinical_evidence(docs), fields=claim_fields)
    return PacketExtraction(docs=docs, claim=claim, conflicts=conflicts)


def clinical_evidence(docs: dict[str, DocExtraction]) -> str:
    """Everything the hospital wrote about the patient's condition, as plain text for the necessity check.
    Text PDFs contribute their text layer; scanned/handwritten documents contribute what was read from them."""
    parts = []
    for d in docs.values():
        if d.doc_type not in CLINICAL_DOCS:
            continue
        if d.text:
            parts.append(d.text)
        else:   # scan: no text layer, so use the extracted content
            parts += [str(f.value) for f in d.fields.values() if f.value is not None and f.name in ("diagnosis", "impression")]
            parts += [" ".join(str(v) for v in i.values()) for i in d.items]
    return "\n".join(parts)
