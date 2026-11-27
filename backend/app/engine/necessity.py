"""Medical-necessity check: do the submitted clinical documents support the admission?

For the procedure's clinical guideline (los_guidelines.csv) the admission criteria are written as groups of evidence
terms. Each group needs at least one hit in the text of the clinical documents (discharge summary, prescription, lab
report). Nothing is inferred by an LLM here: the check is a deterministic, citable comparison, and it only raises
flags, never a decision.
"""
import re

from ..schemas import Claim, Flag, FlagKind
from .los import find_guideline
from .refdata import RefData

MIN_READABLE_CHARS = 40


def _hit(term: str, text: str) -> bool:
    # short terms (ph, ct, usg...) must be whole words so "ph" does not match "phacoemulsification"
    return re.search(rf"\b{re.escape(term)}\b", text) is not None if len(term) <= 3 else term in text


def check(c: Claim, ref: RefData) -> list[Flag]:
    g = find_guideline(c, ref)
    if not g or not g["evidence"]:
        return []
    cite = (f"Clinical guideline {g['code']} ({g['procedure']}) - admission criteria: {g['admission_criteria']}. "
            f"Evidence looked for in the clinical documents: "
            + "; ".join(f"{label} ({', '.join(terms[:5])}{'...' if len(terms) > 5 else ''})" for label, terms in g["evidence"]))
    text = (c.clinical_evidence or "").lower()
    if len(text.strip()) < MIN_READABLE_CHARS:
        return [Flag(kind=FlagKind.MEDICAL_NECESSITY, severity="medium",
                     message="No readable clinical notes were submitted, so medical necessity could not be checked "
                             "automatically. A reviewer should confirm the admission was necessary.", evidence=cite)]
    missing = [label for label, terms in g["evidence"] if not any(_hit(t, text) for t in terms)]
    if not missing:
        return []
    everything = len(missing) == len(g["evidence"])
    return [Flag(kind=FlagKind.MEDICAL_NECESSITY, severity="high" if everything else "medium",
                 message=(f"The submitted clinical documents do not show why {g['procedure'].lower()} was needed: "
                          + ("none of the guideline's admission criteria are evidenced."
                             if everything else f"nothing found for {', '.join(missing)}.")),
                 evidence=cite)]
