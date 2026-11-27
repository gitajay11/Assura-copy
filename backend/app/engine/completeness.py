"""Document completeness (clause 9.1)."""
from ..schemas import ClaimType, Flag, FlagKind
from .refdata import RefData


def missing_docs(present: set[str], claim_type: ClaimType, ref: RefData) -> list[str]:
    required = ref.rules["completeness"]["required_docs"][claim_type.value]
    return [d for d in required if d not in present]


def completeness_flags(missing: list[str], ref: RefData) -> list[Flag]:
    cid = ref.rules["completeness"]["clause_id"]
    return [Flag(kind=FlagKind.MISSING_DOC, severity="high",
                 message=f"Required document missing: {d.replace('_', ' ')}",
                 evidence=f"Clause {cid}: {ref.clause_text(cid)}") for d in missing]
