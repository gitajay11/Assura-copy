"""SQLModel tables. JSON blobs kept as text columns for speed."""
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Column, LargeBinary
from sqlmodel import Field, SQLModel, create_engine

from .config import settings


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ClaimRow(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    patient: str = ""
    policy_no: str = ""
    hospital: str = ""
    claim_type: str = "discharge"
    submitted_by: str = ""   # hospital that raised the claim (scopes the hospital portal)
    provider: str = ""       # insurance provider id (arogya | jeevan)
    declared_policy_no: str = ""   # policy number the hospital typed when raising the claim
    state: str = "SUBMITTED"
    owner: str = "TPA-AI"
    pending_action: str = ""
    delay_reason: str = ""
    sla_due_at: Optional[datetime] = None
    risk_score: float = 0.0
    confidence: float = 0.0
    recommendation: str = ""
    claim_json: str = "{}"
    decision_json: str = "{}"
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class Document(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(index=True)
    type: str = "other"
    file_path: str = ""
    extracted_json: str = "{}"


class RuleResultRow(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(index=True)
    rule_id: str
    status: str
    clause_id: Optional[str] = None
    clause_text: Optional[str] = None
    evidence: str = ""
    amount_impact: float = 0.0
    confidence: float = 0.95


class FlagRow(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(index=True)
    kind: str
    severity: str = "medium"
    message: str
    evidence: Optional[str] = None


class AuditEvent(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(index=True)
    ts: datetime = Field(default_factory=_now)
    actor: str  # AI | reviewer:<name> | system
    action: str
    before: str = ""
    after: str = ""
    reason: str = ""


class Message(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(index=True)
    audience: str  # patient | hospital
    text: str
    lang: str = "en"
    created_at: datetime = Field(default_factory=_now)


class EmailLog(SQLModel, table=True):
    """Every patient e-mail Assura tried to send: what it said, to whom, and whether the mail server took it."""
    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(index=True)
    state: str = ""          # the claim state this update was about
    to_addr: str = ""
    subject: str = ""
    body_text: str = ""
    body_html: str = ""
    status: str = "pending"  # sent | failed | skipped
    error: str = ""
    created_at: datetime = Field(default_factory=_now)


class StoredFile(SQLModel, table=True):
    """An uploaded document kept in the database. The uploads folder is only a working copy: on hosts with a temporary disk
    (Render's free plan) it is wiped on every restart, so the folder is rebuilt from these rows when a claim is opened."""
    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(index=True)
    name: str
    data: bytes = Field(sa_column=Column(LargeBinary, nullable=False))


class AppealFile(SQLModel, table=True):
    """A document the patient attached to an appeal. Kept apart from the hospital's files on purpose: it is evidence for the
    human reviewer and never goes through extraction, so a patient's upload cannot change what the rules engine read."""
    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(index=True)
    name: str
    data: bytes = Field(sa_column=Column(LargeBinary, nullable=False))


class PatientAccount(SQLModel, table=True):
    """A patient who signed up in the portal. Kept in the database (not a file) so sign-ups survive a restart on a host
    with a temporary disk. Only a salted PBKDF2 hash of the password is stored. Email and mobile are stored in their
    canonical form (lower-case email, bare 10-digit mobile) and are each unique."""
    id: Optional[int] = Field(default=None, primary_key=True)
    patient_id: str = Field(index=True, unique=True)
    first_name: str
    last_name: str
    email: str = Field(index=True, unique=True)
    mobile: str = Field(index=True, unique=True)
    password_hash: str
    created_at: datetime = Field(default_factory=_now)


class PatientPreference(SQLModel, table=True):
    """Choices a patient makes in the portal. Its own table, so seeded demo patients (who have no account row) can have them too."""
    patient_id: str = Field(primary_key=True)
    mail_lang: str = "en"               # language of their e-mails: en, ta or both


class PurchasedPolicy(SQLModel, table=True):
    """A policy a patient bought in the portal. It is a full policy record (same fields as data/policies.json), so the
    rules engine, hospital claim entry and patient views treat it exactly like a seeded policy (see refdata.PolicyBook)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    patient_id: str = Field(index=True)
    policy_no: str = Field(index=True, unique=True)
    provider: str
    plan: str
    holder_name: str
    dob: str
    gender: str
    sum_insured: int
    premium: int
    inception_date: str
    period_start: str
    period_end: str
    declared_ped: str = "[]"            # JSON list of declared pre-existing conditions
    created_at: datetime = Field(default_factory=_now)


def make_engine(url: str):
    """SQLite for local work, or Postgres (for example Neon) when DATABASE_URL points at one."""
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    # pre-ping + recycle: serverless Postgres closes idle connections, so test one before using it
    return create_engine(url, pool_pre_ping=True, pool_recycle=300, pool_size=5, max_overflow=5)


engine = make_engine(settings.database_url)


def init_db() -> None:
    SQLModel.metadata.create_all(engine)


def get_session():
    """FastAPI dependency. Looks `engine` up at call time so tests can swap the database."""
    from sqlmodel import Session
    with Session(engine) as s:
        yield s
