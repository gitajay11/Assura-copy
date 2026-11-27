"""Classify a document. Cheap keyword heuristic first; LLM only for scans or unclear text."""
from ..llm import chat_json
from ..schemas import DocType
from .ingest import Source

# phrase -> weight. Matched case-insensitively against the text layer.
SIGNALS: dict[DocType, dict[str, int]] = {
    DocType.BILL: {"final hospital bill": 5, "total bill amount": 4, "bill no": 2, "invoice": 2, "rate (rs": 2},
    DocType.DISCHARGE_SUMMARY: {"discharge summary": 5, "hospital course": 3, "discharge advice": 2},
    DocType.PREAUTH_FORM: {"pre-authorisation": 5, "pre-authorization": 5, "estimated cost": 2, "planned procedure": 2},
    DocType.ID_PROOF: {"photo id": 5, "id no": 2, "date of birth": 1},
    DocType.PRESCRIPTION: {"prescription": 4, "rx": 2, "dosage": 2},
    DocType.LAB_REPORT: {"lab report": 4, "reference range": 3, "specimen": 2},
    DocType.POLICY: {"policy wording": 5, "policy schedule": 5, "certificate of insurance": 4, "sum insured": 2},
}
MIN_SCORE = 5


def heuristic(text: str) -> tuple[DocType | None, int]:
    t = text.lower()
    scores = {d: sum(w for k, w in sig.items() if k in t) for d, sig in SIGNALS.items()}
    best = max(scores, key=scores.get)
    ranked = sorted(scores.values(), reverse=True)
    if ranked[0] >= MIN_SCORE and ranked[0] > ranked[1]:
        return best, ranked[0]
    return None, ranked[0]


PROMPT = ("Classify this hospital/insurance claim document. Answer JSON: "
          '{"doc_type": one of ' + str([d.value for d in DocType]) + ', "confidence": 0-1}. '
          "bill = itemised hospital bill; discharge_summary = clinical summary at discharge; "
          "preauth_form = cashless pre-authorisation request; id_proof = government photo ID; "
          "prescription; lab_report; policy = insurance policy wording; other.")


def classify(src: Source) -> tuple[DocType, str]:
    """Returns (doc_type, method)."""
    if src.text:
        dt, _ = heuristic(src.text)
        if dt:
            return dt, "heuristic"
        content = [{"type": "text", "text": PROMPT + "\n\nDOCUMENT TEXT:\n" + src.text[:3000]}]
        vision = False
    else:
        content = [{"type": "text", "text": PROMPT}] + [
            {"type": "image_url", "image_url": {"url": u}} for u in src.images[:1]]
        vision = True
    out = chat_json([{"role": "user", "content": content if vision else content[0]["text"]}], vision=vision)
    try:
        return DocType(out.get("doc_type", "other")), "llm"
    except ValueError:
        return DocType.OTHER, "llm"
