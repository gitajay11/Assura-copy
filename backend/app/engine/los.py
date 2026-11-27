"""Length-of-stay check against reference guidelines (clause 5.4). Produces flags, never a decision."""
from typing import Optional

from ..schemas import Claim, Flag, FlagKind
from .refdata import RefData
from .util import clinical_text, nights


def find_guideline(c: Claim, ref: RefData) -> Optional[dict]:
    text = clinical_text(c)
    hits = [g for g in ref.los if any(k in text for k in g["keywords"])]
    return max(hits, key=lambda g: max(len(k) for k in g["keywords"] if k in text)) if hits else None


def check(c: Claim, ref: RefData) -> list[Flag]:
    g, n = find_guideline(c, ref), nights(c)
    if not g or n is None or n <= g["max_los"]:
        return []
    cid = ref.rules["los"]["clause_id"]
    base = (f"Stay of {n} night(s) for {g['procedure']} exceeds the guideline maximum of {g['max_los']} "
            f"(typical {g['typical_los']}).")
    ev = (f"Clinical guideline {g['code']} ({g['procedure']}): expected stay {g['min_los']}-{g['max_los']} night(s), "
          f"typical {g['typical_los']}. Guideline note: {g['notes']}. Policy clause {cid}: {ref.clause_text(cid)}")
    if c.los_justification:
        return [Flag(kind=FlagKind.LOS, severity="medium",
                     message=f"{base} The discharge summary gives a justification, but the reviewer should confirm "
                             f"it explains the extra days: \"{c.los_justification}\"", evidence=ev)]
    return [Flag(kind=FlagKind.LOS, severity="high",
                 message=f"{base} No complication or reason for the extended stay is documented.", evidence=ev)]
