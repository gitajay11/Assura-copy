"""Canonical contracts. Everything else depends on these — change deliberately."""
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class DocType(str, Enum):
    BILL = "bill"
    DISCHARGE_SUMMARY = "discharge_summary"
    PRESCRIPTION = "prescription"
    LAB_REPORT = "lab_report"
    PREAUTH_FORM = "preauth_form"
    ID_PROOF = "id_proof"
    POLICY = "policy"
    OTHER = "other"


class ClaimType(str, Enum):
    PREAUTH = "preauth"
    DISCHARGE = "discharge"


class ClaimState(str, Enum):
    SUBMITTED = "SUBMITTED"
    DOCS_CHECK = "DOCS_CHECK"
    INCOMPLETE = "INCOMPLETE"
    AWAITING_HOSPITAL = "AWAITING_HOSPITAL"
    AI_REVIEW = "AI_REVIEW"
    REVIEWER_QUEUE = "REVIEWER_QUEUE"
    QUERY_RAISED = "QUERY_RAISED"
    APPROVED = "APPROVED"
    SETTLEMENT = "SETTLEMENT"
    REJECTED = "REJECTED"


class Owner(str, Enum):
    HOSPITAL = "Hospital"
    TPA_AI = "TPA-AI"
    REVIEWER = "Reviewer"
    INSURER = "Insurer"
    PATIENT = "Patient"


class RuleStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    REVIEW = "REVIEW"


class FlagKind(str, Enum):
    MISSING_DOC = "MISSING_DOC"
    BILLING = "BILLING"
    LOS = "LOS"
    MISMATCH = "MISMATCH"
    DUPLICATE = "DUPLICATE"
    UNREADABLE = "UNREADABLE"   # a submitted file could not be opened or read
    MEDICAL_NECESSITY = "MEDICAL_NECESSITY"   # admission/treatment not supported by the clinical documents
    FUTURE_DATE = "FUTURE_DATE"   # a stay being claimed for has not happened yet
    UNCLEAR = "UNCLEAR"   # key values were read from a handwritten/scanned image: the reviewer should check them


class Recommendation(str, Enum):
    AUTO_READY = "AUTO_READY"
    APPROVE = "APPROVE"
    PARTIAL = "PARTIAL"
    QUERY = "QUERY"
    REJECT = "REJECT"
    REIMBURSEMENT = "REIMBURSEMENT"


class ExtractedField(BaseModel):
    name: str
    value: Any = None
    confidence: float = Field(ge=0, le=1, default=0.0)
    source_doc: Optional[str] = None
    source_snippet: Optional[str] = None


class BillLine(BaseModel):
    description: str
    category: Optional[str] = None  # room | icu | pharmacy | consumable | procedure | lab | other
    date: Optional[str] = None  # ISO yyyy-mm-dd
    qty: float = 1
    unit_price: float = 0
    amount: float = 0


class Claim(BaseModel):
    """Canonical extracted claim, merged across documents."""
    patient_name: Optional[str] = None
    patient_dob: Optional[str] = None
    patient_age: Optional[int] = None
    policy_no: Optional[str] = None
    hospital: Optional[str] = None
    diagnosis: Optional[str] = None
    procedure: Optional[str] = None
    admission_date: Optional[str] = None
    discharge_date: Optional[str] = None
    room_type: Optional[str] = None
    room_rent_per_day: Optional[float] = None
    bill_total: Optional[float] = None
    estimated_cost: Optional[float] = None   # from the pre-authorisation form
    bill_lines: list[BillLine] = []
    medications: list[str] = []              # prescribed drug names (prescription)
    lab_tests: list[str] = []                # reported test names (lab report)
    clinical_evidence: str = ""              # text of the clinical documents (discharge summary, prescription, lab report)
    los_justification: Optional[str] = None
    fields: list[ExtractedField] = []  # per-field confidence + source


class DocExtraction(BaseModel):
    """Extraction result for one document."""
    doc_type: DocType
    source_file: str
    method: str = "text"  # text | vision
    classified_by: str = "heuristic"  # heuristic | llm
    fields: dict[str, ExtractedField] = {}
    bill_lines: list[BillLine] = []
    items: list[dict] = []  # rows of a prescription (medications) or lab report (tests)
    notes: list[str] = []  # validation notes (arithmetic, unverified snippets...)
    text: str = ""  # text layer of the document (empty for scans); used for the clinical-evidence check


class FieldConflict(BaseModel):
    field: str
    values: dict[str, Any]  # doc_type -> value


class PacketExtraction(BaseModel):
    docs: dict[str, DocExtraction] = {}
    claim: Claim = Claim()
    conflicts: list[FieldConflict] = []
    failed_files: list[dict] = []   # [{file, reason}] files that could not be opened/read (not LLM outages)


class RuleResult(BaseModel):
    rule_id: str
    status: RuleStatus
    clause_id: Optional[str] = None
    clause_text: Optional[str] = None
    evidence: str = ""
    amount_impact: float = 0.0
    confidence: float = Field(ge=0, le=1, default=0.95)


class Flag(BaseModel):
    kind: FlagKind
    severity: str = "medium"  # low | medium | high
    message: str
    evidence: Optional[str] = None


class PayableBreakdown(BaseModel):
    claimed: float = 0
    disallowed: list[dict] = []  # {item, amount, clause_id, reason}
    payable: float = 0
    patient_owes: float = 0


class Decision(BaseModel):
    recommendation: Recommendation
    confidence: float
    risk_score: float
    needs_reviewer: bool
    explanation: str
    breakdown: Optional[PayableBreakdown] = None
    # what the rules would pay if a reviewer approves despite a REJECT/REIMBURSEMENT recommendation (never shown as a decision)
    if_approved: Optional[PayableBreakdown] = None


class Evaluation(BaseModel):
    """Everything the engines produce for one claim. The rules decide; nothing here comes from an LLM."""
    next_state: ClaimState
    owner: Owner
    missing_docs: list[str] = []
    rule_results: list[RuleResult] = []
    flags: list[Flag] = []
    decision: Decision
