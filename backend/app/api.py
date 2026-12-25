"""HTTP API. Thin: parsing and error mapping only; logic lives in claims.py / audit.py / engine."""
import json
import mimetypes
import secrets
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from . import analytics, assistant, audit, auth, brochure, claims, explain, mailtext, models, notifications, notify, purchase
from .config import settings
from .engine import refdata
from . import llm
from .llm import LLMUnavailable
from .models import ClaimRow, Document, EmailLog, PatientAccount, get_session
from .schemas import ClaimType
from .tracker import IllegalTransition

router = APIRouter()
PACKETS = Path(__file__).resolve().parents[2] / "data" / "packets"


def _get(s: Session, claim_id: int) -> ClaimRow:
    row = s.get(ClaimRow, claim_id)
    if not row:
        raise HTTPException(404, f"Claim {claim_id} not found")
    return row


def _read(files: list[UploadFile]) -> dict[str, bytes]:
    return {f.filename or "upload": f.file.read() for f in files}


def _guard(fn, *a, **k):
    try:
        return fn(*a, **k)
    except claims.BadRequest as e:
        raise HTTPException(400, str(e))
    except IllegalTransition as e:
        raise HTTPException(409, str(e))
    except LLMUnavailable as e:
        raise HTTPException(503, f"Extraction unavailable: {e}")


class Decision(BaseModel):
    action: str                       # approve | reject | query
    reviewer: str = "reviewer"
    reason: str = ""                  # internal: recorded in the audit trail, never shown to the patient
    query_text: str = ""
    patient_note: str = ""            # optional, rejection only: explanation written for the patient's portal
    confirm_high_risk: bool = False   # must be true to approve a claim whose risk is above the high-risk threshold


@router.get("/providers")
def providers():
    """The insurance providers a hospital can raise claims against."""
    return list(refdata.load().providers.values())


# ---- insurer console: login id + password -> signed token; every call below is scoped to the token's provider
class Login(BaseModel):
    login_id: str
    password: str


@router.post("/insurer/login")
def insurer_login(body: Login):
    user = auth.authenticate(body.login_id, body.password, "insurer")
    if not user:   # same message for unknown id and wrong password
        raise HTTPException(401, "Invalid login id or password")
    prov = refdata.load().providers[user["provider"]]
    return dict(token=auth.make_token(user["provider"], user["login_id"], "insurer"), provider=prov["id"],
                provider_name=prov["name"], provider_short=prov["short"], login_id=user["login_id"],
                expires_in=settings.token_ttl_hours * 3600)


@router.get("/insurer/me")
def insurer_me(ins: dict = Depends(auth.current_insurer)):
    prov = refdata.load().providers[ins["provider"]]
    return dict(provider=prov["id"], provider_name=prov["name"], provider_short=prov["short"], login_id=ins["login_id"])


def _insurer_claim(s: Session, claim_id: int, ins: dict) -> ClaimRow:
    """A claim, only if it is insured by the signed-in insurer's provider."""
    row = _get(s, claim_id)
    if row.provider != ins["provider"]:
        raise HTTPException(403, "This claim is insured by another provider")
    return row


@router.get("/insurer/analytics")
def insurer_analytics(days: Optional[int] = Query(None, ge=1, le=3650), ins: dict = Depends(auth.current_insurer), s: Session = Depends(get_session)):
    return analytics.report(s, ins["provider"], days)


@router.get("/insurer/notifications")
def insurer_notifications(ins: dict = Depends(auth.current_insurer), s: Session = Depends(get_session)):
    return notifications.feed(s, "insurer", ClaimRow.provider == ins["provider"])


@router.get("/hospital/notifications")
def hospital_notifications(hospital: str = Depends(auth.current_hospital), s: Session = Depends(get_session)):
    return notifications.feed(s, "hospital", ClaimRow.submitted_by == hospital)


@router.get("/patient/me/notifications")
def patient_notifications(user: dict = Depends(auth.current_patient), s: Session = Depends(get_session)):
    return notifications.feed(s, "patient", claims.OWNER.in_(user["policies"]))


@router.get("/claims")
def list_claims(state: Optional[str] = None, ins: dict = Depends(auth.current_insurer),
                s: Session = Depends(get_session)):
    q = select(ClaimRow).where(ClaimRow.provider == ins["provider"]).order_by(ClaimRow.updated_at.desc())
    if state:
        q = q.where(ClaimRow.state == state)
    return [claims.summary(r) for r in s.exec(q)]


@router.get("/claims/{claim_id}")
def get_claim(claim_id: int, ins: dict = Depends(auth.current_insurer), s: Session = Depends(get_session)):
    return claims.detail(s, _insurer_claim(s, claim_id, ins))


@router.post("/claims/{claim_id}/process")
def process_claim(claim_id: int, ins: dict = Depends(auth.current_insurer), s: Session = Depends(get_session)):
    row = _insurer_claim(s, claim_id, ins)
    _guard(claims.process, s, row)
    s.refresh(row)
    return claims.detail(s, row)


@router.post("/claims/{claim_id}/documents")
def add_documents(claim_id: int, files: list[UploadFile] = File(...), ins: dict = Depends(auth.current_insurer),
                        s: Session = Depends(get_session)):
    row = _insurer_claim(s, claim_id, ins)
    _guard(claims.add_documents, s, row, _read(files), f"insurer:{ins['login_id']}")
    _guard(claims.process, s, row)
    s.refresh(row)
    return claims.detail(s, row)


@router.post("/claims/{claim_id}/decision")
def decide(claim_id: int, body: Decision, ins: dict = Depends(auth.current_insurer),
           s: Session = Depends(get_session)):
    row = _insurer_claim(s, claim_id, ins)
    reviewer = f"{body.reviewer.strip() or 'reviewer'} ({ins['login_id']})"   # name typed + the account that acted
    _guard(claims.decide, s, row, body.action, reviewer, body.reason, body.query_text, body.patient_note, body.confirm_high_risk)
    s.refresh(row)
    return claims.detail(s, row)


@router.post("/claims/{claim_id}/settle")
def settle(claim_id: int, ins: dict = Depends(auth.current_insurer), s: Session = Depends(get_session)):
    row = _insurer_claim(s, claim_id, ins)
    _guard(claims.settle, s, row, f"insurer:{ins['login_id']}")
    s.refresh(row)
    return claims.detail(s, row)


@router.get("/claims/{claim_id}/tracker")
def get_tracker(claim_id: int, ins: dict = Depends(auth.current_insurer), s: Session = Depends(get_session)):
    return claims.track(_insurer_claim(s, claim_id, ins))


# ---- hospital portal: login id + password -> signed token; every call below is scoped to the token's hospital
@router.post("/hospital/login")
def hospital_login(body: Login):
    user = auth.authenticate(body.login_id, body.password, "hospital")
    if not user:   # same message for unknown id and wrong password
        raise HTTPException(401, "Invalid login id or password")
    return dict(token=auth.make_token(user["hospital"], user["login_id"], "hospital"), hospital=user["hospital"],
                login_id=user["login_id"], expires_in=settings.token_ttl_hours * 3600)


def _own(s: Session, claim_id: int, hospital: str) -> ClaimRow:
    row = _get(s, claim_id)
    if row.submitted_by != hospital:
        raise HTTPException(403, "This claim belongs to another hospital")
    return row


@router.get("/hospital/me")
def hospital_me(hospital: str = Depends(auth.current_hospital)):
    h = refdata.load().hospitals.get(hospital.lower(), {})
    return dict(hospital=hospital, address=h.get("address", ""), network=h.get("network"))


@router.get("/hospital/claims")
def hospital_claims(hospital: str = Depends(auth.current_hospital), s: Session = Depends(get_session)):
    rows = s.exec(select(ClaimRow).where(ClaimRow.submitted_by == hospital).order_by(ClaimRow.updated_at.desc()))
    return [claims.hospital_view(s, r) for r in rows]


@router.get("/hospital/claims/{claim_id}")
def hospital_claim(claim_id: int, hospital: str = Depends(auth.current_hospital), s: Session = Depends(get_session)):
    return claims.hospital_view(s, _own(s, claim_id, hospital))


class PolicyCheck(BaseModel):
    provider: str
    policy_no: str


@router.post("/hospital/policy-check")
def hospital_policy_check(body: PolicyCheck, hospital: str = Depends(auth.current_hospital)):
    """Live validation for the new-claim form. Reveals only what a cashless desk needs: holder name and validity."""
    pol = _guard(claims.verify_policy, body.provider, body.policy_no)
    return dict(valid=True, policy_no=pol["policy_no"], holder_name=pol["holder_name"], plan=pol["plan"],
                valid_until=pol["period_end"], provider=pol["provider"])


@router.post("/hospital/claims", status_code=201)
def hospital_submit(provider: str = Form(...), policy_no: str = Form(...), files: list[UploadFile] = File(...),
                          claim_type: ClaimType = Form(ClaimType.DISCHARGE),
                          hospital: str = Depends(auth.current_hospital), s: Session = Depends(get_session)):
    pol = _guard(claims.verify_policy, provider, policy_no)   # re-checked here: never trust the form's live check
    row = _guard(claims.create_claim, s, _read(files), claim_type, "hospital", hospital,
                 provider, pol["policy_no"])
    _guard(claims.process, s, row)
    s.refresh(row)
    return claims.hospital_view(s, row)


@router.post("/hospital/claims/{claim_id}/documents")
def hospital_add_documents(claim_id: int, files: list[UploadFile] = File(...),
                                 hospital: str = Depends(auth.current_hospital), s: Session = Depends(get_session)):
    row = _own(s, claim_id, hospital)
    _guard(claims.add_documents, s, row, _read(files), f"hospital:{hospital}")
    _guard(claims.process, s, row)
    s.refresh(row)
    return claims.hospital_view(s, row)


@router.get("/hospital/documents/{claim_id}/{doc_id}")
def hospital_document(claim_id: int, doc_id: int, hospital: str = Depends(auth.current_hospital),
                      s: Session = Depends(get_session)):
    _own(s, claim_id, hospital)
    return _send_document(s, claim_id, doc_id)


def _send_document(s: Session, claim_id: int, doc_id: int) -> FileResponse:
    d = s.get(Document, doc_id)
    if not d or d.claim_id != claim_id:
        raise HTTPException(404, "Document not found")
    p = claims.claim_dir(claim_id) / d.file_path
    if not p.exists():
        raise HTTPException(404, "File missing on disk")
    return FileResponse(p)


def _samples() -> list[dict]:
    out = json.loads((PACKETS / "manifest.json").read_text(encoding="utf-8"))
    pols = refdata.load().policies
    for m in out:
        gt = json.loads((PACKETS / m["folder"] / "ground_truth.json").read_text(encoding="utf-8"))
        m["hospital"] = gt["claim"]["hospital"]
        m["policy_no"] = gt["claim"]["policy_no"]
        m["provider"] = pols[m["policy_no"]]["provider"]
        m.setdefault("claim_type", "discharge")
    return out


@router.get("/hospital/samples")
def hospital_samples(hospital: str = Depends(auth.current_hospital)):
    return [m for m in _samples() if m["hospital"] == hospital]


@router.post("/hospital/samples/{packet_id}/submit", status_code=201)
def hospital_submit_sample(packet_id: str, hospital: str = Depends(auth.current_hospital),
                           s: Session = Depends(get_session)):
    """Demo helper: raise a generated sample claim, only for packets that belong to the signed-in hospital."""
    if packet_id not in {m["packet_id"] for m in _samples() if m["hospital"] == hospital}:
        raise HTTPException(403, "That sample belongs to another hospital")
    folder = next(PACKETS.glob(f"{packet_id}_*"))
    files = {p.name: p.read_bytes() for p in folder.iterdir() if p.suffix.lower() in claims.ALLOWED_EXT}
    sample = next(m for m in _samples() if m["packet_id"] == packet_id)
    row = _guard(claims.create_claim, s, files, ClaimType(sample["claim_type"]), "hospital", hospital,
                 sample["provider"], sample["policy_no"])
    _guard(claims.process, s, row)
    s.refresh(row)
    return claims.hospital_view(s, row)


# ---- patient portal: email or mobile number + password -> signed token; scoped to the patient's own policies
class PatientLogin(BaseModel):
    identifier: str      # email address or 10-digit mobile number
    password: str


def _mask_mobile(m: str) -> str:
    return f"{m[:2]}******{m[-2:]}"


class PatientSignup(BaseModel):
    first_name: str
    last_name: str
    mobile: str
    email: str
    password: str
    confirm_password: str


@router.post("/patient/signup", status_code=201)
def patient_signup(body: PatientSignup, s: Session = Depends(get_session)):
    """Register a new patient (stored in the database). Signs them in straight away."""
    try:
        first, last, mobile, email = auth.validate_signup(body.first_name, body.last_name, body.mobile, body.email,
                                                          body.password, body.confirm_password)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if auth.account_exists(email, mobile):
        raise HTTPException(409, "An account with this email or mobile number already exists. Please sign in.")
    acct = PatientAccount(patient_id="PAT-" + secrets.token_hex(5).upper(), first_name=first, last_name=last, email=email,
                          mobile=mobile, password_hash=auth.hash_password(body.password))
    s.add(acct)
    try:
        s.commit()
    except IntegrityError:                     # two sign-ups raced for the same email / mobile
        s.rollback()
        raise HTTPException(409, "An account with this email or mobile number already exists. Please sign in.")
    name = f"{first} {last}"
    return dict(token=auth.make_token(acct.patient_id, email, "patient"), name=name, patient_id=acct.patient_id,
                login_id=email, expires_in=settings.token_ttl_hours * 3600)


@router.post("/patient/login")
def patient_login(body: PatientLogin):
    if not body.password:
        raise HTTPException(400, "Enter your password")
    if len(body.password) > 128:
        raise HTTPException(400, "Password is too long")
    try:
        user = auth.authenticate(body.identifier, body.password, "patient")
    except auth.IdentifierError as e:          # malformed id: say what is wrong
        raise HTTPException(400, str(e))
    if not user:                               # well-formed but wrong: one message, no hint which part
        raise HTTPException(401, "Incorrect email / mobile number or password")
    return dict(token=auth.make_token(user["patient_id"], user["login_id"], "patient"), name=user["name"],
                patient_id=user["patient_id"], login_id=user["login_id"], expires_in=settings.token_ttl_hours * 3600)


@router.get("/patient/me")
def patient_me(user: dict = Depends(auth.current_patient), s: Session = Depends(get_session)):
    return dict(name=user["name"], email=user["login_id"], mobile=_mask_mobile(user["mobile"]),
                mail_lang=notify.mail_language(s, user["patient_id"]), policies=claims.patient_policies(s, user["policies"]))


class MailLanguage(BaseModel):
    lang: str


@router.put("/patient/me/mail-language")
def patient_mail_language(body: MailLanguage, user: dict = Depends(auth.current_patient), s: Session = Depends(get_session)):
    """The language of this patient's e-mails."""
    if body.lang not in mailtext.CHOICES:
        raise HTTPException(400, "E-mails are available in English, Tamil or both")
    s.merge(models.PatientPreference(patient_id=user["patient_id"], mail_lang=body.lang))
    s.commit()
    return dict(mail_lang=body.lang)


@router.get("/patient/plans")
def patient_plans(dob: str = "", user: dict = Depends(auth.current_patient)):
    """What can be bought: providers, plans (terms come from the rule pack) and, given a date of birth, the premium."""
    ref = refdata.load()
    try:
        plans = purchase.catalogue(dob=dob or None)
    except ValueError:
        plans = purchase.catalogue()
    return dict(providers=[dict(id=p["id"], name=p["name"]) for p in ref.providers.values()], plans=plans,
                earlier=purchase.earlier_details(user["policies"]), ped_choices=purchase.PED_CHOICES, min_age=purchase.MIN_AGE, max_age=purchase.MAX_AGE)


@router.get("/patient/plans/details")
def patient_plan_details(plan: str, user: dict = Depends(auth.current_patient)):
    """Everything about a plan before buying it: benefits, waiting periods, exclusions, the policy wording, the network."""
    spec = next((p for p in purchase.PLANS if p["plan"] == plan), None)
    if not spec:
        raise HTTPException(404, "Plan not found")
    return dict(plan=plan, tagline=spec["tagline"], **claims.policy_terms(dict(plan=plan, sum_insured=spec["sum_insured"])))


def _pdf(data: bytes, name: str) -> Response:
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/patient/plans/brochure")
def patient_plan_brochure(plan: str, age: Optional[int] = Query(None, ge=purchase.MIN_AGE, le=purchase.MAX_AGE), user: dict = Depends(auth.current_patient)):
    """The same details as a PDF to keep or share; with an age, the premium for that age is on the front."""
    try:
        return _pdf(brochure.plan_pdf(plan, age), f"{plan.replace(' ', '-')}-brochure.pdf")
    except ValueError as e:
        raise HTTPException(404, str(e))


class PolicyPurchase(BaseModel):
    provider: str
    plan: str
    dob: str                  # YYYY-MM-DD
    gender: str               # M / F / O
    declared_ped: list[str] = []
    accept_terms: bool = False
    confirm_dob: bool = False   # "yes, this date of birth is right" when it differs from an earlier policy


@router.post("/patient/me/policies", status_code=201)
def patient_buy_policy(body: PolicyPurchase, user: dict = Depends(auth.current_patient), s: Session = Depends(get_session)):
    """Buy a policy for yourself (demo: no payment). It starts today and is yours immediately."""
    if not body.accept_terms:
        raise HTTPException(400, "Please accept the terms to continue")
    try:
        purchase.validate(body.provider, body.plan, body.dob, body.gender, body.declared_ped)
        purchase.check_same_person(purchase.earlier_details(user["policies"]), body.dob, body.gender, body.confirm_dob)
        row = purchase.issue(s, user["patient_id"], user["name"], body.provider, body.plan, body.dob, body.gender,
                             body.declared_ped)
    except purchase.DobDiffers as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    s.commit()
    notify.policy_purchased(row.policy_no, user["login_id"], user["name"])      # confirmation e-mail; never blocks or fails the purchase
    return dict(policy_no=row.policy_no, premium=row.premium,
                policy=claims.patient_policies(s, [row.policy_no])[0])


@router.get("/patient/me/policies/{policy_no}")
def patient_my_policy(policy_no: str, user: dict = Depends(auth.current_patient), s: Session = Depends(get_session)):
    if policy_no not in user["policies"]:
        raise HTTPException(403, "This policy is not one of yours")
    detail = claims.patient_policy_detail(s, policy_no)
    if not detail:
        raise HTTPException(404, "Policy not found")
    return detail


@router.get("/patient/me/policies/{policy_no}/document")
def patient_policy_document(policy_no: str, user: dict = Depends(auth.current_patient), s: Session = Depends(get_session)):
    """The patient's own policy (schedule, cover, wording) as a PDF."""
    return _pdf(brochure.policy_pdf(patient_my_policy(policy_no, user, s)), f"{policy_no}.pdf")


@router.get("/patient/me/claims")
def patient_my_claims(user: dict = Depends(auth.current_patient), s: Session = Depends(get_session)):
    return claims.patient_claims(s, user["policies"])


class Turn(BaseModel):
    q: str = ""
    a: str = ""
    claims: list[int] = []      # the claims that answer was about


class AssistantQuestion(BaseModel):
    question: str
    lang: str = "en"
    history: list[Turn] = []      # earlier turns, only to understand follow-up questions


@router.post("/patient/me/assistant")
def patient_assistant(body: AssistantQuestion, user: dict = Depends(auth.current_patient), s: Session = Depends(get_session)):
    """Answer a question about the signed-in patient's OWN claims and policies, in their language. Facts come from the
    database; the model only phrases them. 503 tells the browser to use its built-in answers instead."""
    if not body.question.strip():
        raise HTTPException(422, "Ask a question first")
    try:
        out = assistant.ask(body.question, body.lang, *claims.assistant_data(s, user["policies"]), history=[h.model_dump() for h in body.history])
    except LLMUnavailable as e:
        raise HTTPException(503, f"The AI assistant is not available right now: {e}")
    return dict(**out, source="ai")


MAX_AUDIO = 5 * 1024 * 1024


@router.post("/patient/me/assistant/transcribe")
def patient_transcribe(audio: UploadFile = File(...), lang: str = Form("en"), user: dict = Depends(auth.current_patient)):
    """Speech to text (Whisper) for the voice assistant. The clip is not stored, only its transcript is returned."""
    data = audio.file.read(MAX_AUDIO + 1)
    if not data:
        raise HTTPException(422, "No audio was received")
    if len(data) > MAX_AUDIO:
        raise HTTPException(413, "That recording is too long. Please keep it under a minute.")
    try:
        code = lang if lang in assistant.LANGUAGES else None
        text = llm.transcribe(data, audio.filename or "speech.webm", code,
                              model=settings.groq_stt_model_indic if code and code != "en" else None,
                              prompt=assistant.STT_HINT.get(code or "", ""))
    except LLMUnavailable as e:
        raise HTTPException(503, f"Speech recognition is not available right now: {e}")
    return dict(text=text)


@router.get("/patient/me/claims/{claim_id}")
def patient_my_claim(claim_id: int, user: dict = Depends(auth.current_patient), s: Session = Depends(get_session)):
    return claims.patient_portal_view(s, _patient_claim(s, claim_id, user))


def _patient_claim(s: Session, claim_id: int, user: dict) -> ClaimRow:
    row = _get(s, claim_id)
    if claims.owner_policy(row) not in user["policies"]:
        raise HTTPException(403, "This claim is not on one of your policies")
    return row


@router.get("/patient/me/claims/{claim_id}/files/{filename}")
def patient_claim_file(claim_id: int, filename: str, user: dict = Depends(auth.current_patient),
                       s: Session = Depends(get_session)):
    """Open one of the documents the hospital submitted for the patient's own claim."""
    row = _patient_claim(s, claim_id, user)
    if filename not in {f["name"] for f in claims.claim_files(s, row)}:      # only files that really belong to the claim
        raise HTTPException(404, "Document not found")
    return FileResponse(claims.claim_dir(claim_id) / filename)


@router.post("/patient/me/claims/{claim_id}/appeal")
def patient_appeal(claim_id: int, reason: str = Form(""), files: list[UploadFile] = File([]),
                   user: dict = Depends(auth.current_patient), s: Session = Depends(get_session)):
    """Ask for a rejected claim to be looked at again. A different reviewer at the insurer decides."""
    row = _patient_claim(s, claim_id, user)
    _guard(claims.appeal, s, row, reason, _read(files))
    s.refresh(row)
    return claims.patient_portal_view(s, row)


def _send_appeal_file(s: Session, row: ClaimRow, filename: str) -> Response:
    data = claims.appeal_file(s, row, filename)
    if data is None:
        raise HTTPException(404, "Document not found")
    return Response(data, media_type=mimetypes.guess_type(filename)[0] or "application/octet-stream",
                    headers={"X-Content-Type-Options": "nosniff"})


@router.get("/patient/me/claims/{claim_id}/appeal-files/{filename}")
def patient_appeal_file(claim_id: int, filename: str, user: dict = Depends(auth.current_patient), s: Session = Depends(get_session)):
    return _send_appeal_file(s, _patient_claim(s, claim_id, user), filename)


@router.get("/claims/{claim_id}/appeal-files/{filename}")
def insurer_appeal_file(claim_id: int, filename: str, ins: dict = Depends(auth.current_insurer), s: Session = Depends(get_session)):
    return _send_appeal_file(s, _insurer_claim(s, claim_id, ins), filename)


# ---- patient tracking without signing in (demo-grade: policy number + date of birth, minimal view)
class PatientLookup(BaseModel):
    policy_no: str
    dob: str          # YYYY-MM-DD


@router.post("/patient/lookup")
def patient_lookup(body: PatientLookup, s: Session = Depends(get_session)):
    try:
        found = claims.patient_lookup(s, body.policy_no, body.dob)
    except LookupError as e:
        raise HTTPException(404, str(e))
    # proof that the caller knew the policy number and date of birth: opens these claims only
    token = auth.make_token(body.policy_no.strip().upper(), "lookup", "track")
    return [{**c, "access": token} for c in found]


def _viewable(s: Session, claim_id: int, viewer: dict) -> ClaimRow:
    """The claim, only for someone entitled to it. "Not yours" and "does not exist" look the same, so ids cannot be probed."""
    row, role, sub = s.get(ClaimRow, claim_id), viewer["role"], viewer["sub"]
    if row and ((role == "track" and claims.owner_policy(row) == sub)
                or (role == "insurer" and row.provider == sub)
                or (role == "hospital" and row.submitted_by == sub)
                or (role == "patient" and claims.owner_policy(row) in auth.patient_policy_numbers(sub))):
        return row
    raise HTTPException(404, f"Claim {claim_id} not found")


@router.get("/patient/claims/{claim_id}")
def patient_claim(claim_id: int, viewer: dict = Depends(auth.claim_viewer), s: Session = Depends(get_session)):
    return claims.patient_view(_viewable(s, claim_id, viewer))


@router.get("/claims/{claim_id}/patient-message")
def patient_message(claim_id: int, lang: str = "en", viewer: dict = Depends(auth.claim_viewer),
                    s: Session = Depends(get_session)):
    """Plain-language status for the patient. Hindi is phrased by the LLM from rule-engine facts, with guards."""
    row = _viewable(s, claim_id, viewer)
    facts = explain.patient_facts(row, claims._load(row))
    facts["delay_reason"] = claims.track(row)["delay_reason"]
    return explain.patient_message(facts, lang)


@router.get("/claims/{claim_id}/emails")
def get_emails(claim_id: int, ins: dict = Depends(auth.current_insurer), s: Session = Depends(get_session)):
    """The updates e-mailed to the patient about this claim, and whether each one was sent."""
    _insurer_claim(s, claim_id, ins)
    rows = s.exec(select(EmailLog).where(EmailLog.claim_id == claim_id).order_by(EmailLog.id))
    return [dict(id=m.id, ts=m.created_at.isoformat(), state=m.state, to=m.to_addr, subject=m.subject, status=m.status,
                 error=m.error, text=m.body_text) for m in rows]


@router.get("/claims/{claim_id}/audit")
def get_audit(claim_id: int, ins: dict = Depends(auth.current_insurer), s: Session = Depends(get_session)):
    _insurer_claim(s, claim_id, ins)
    return [dict(ts=a.ts.isoformat(), actor=a.actor, action=a.action, before=a.before, after=a.after,
                 reason=a.reason) for a in audit.trail(s, claim_id)]


@router.get("/claims/{claim_id}/documents/{doc_id}/file")
def document_file(claim_id: int, doc_id: int, ins: dict = Depends(auth.current_insurer),
                  s: Session = Depends(get_session)):
    _insurer_claim(s, claim_id, ins)
    return _send_document(s, claim_id, doc_id)


# ---- insurer-console demo helpers: raise the synthetic packets that belong to the signed-in provider
@router.get("/demo/packets")
def demo_packets(ins: dict = Depends(auth.current_insurer)):
    return [m for m in _samples() if m["provider"] == ins["provider"]]


@router.post("/demo/packets/{packet_id}/submit", status_code=201)
def submit_demo_packet(packet_id: str, ins: dict = Depends(auth.current_insurer), s: Session = Depends(get_session)):
    """Raise a generated sample as if its hospital had submitted it (it then also shows in that hospital's portal)."""
    sample = next((m for m in _samples() if m["packet_id"] == packet_id), None)
    if not sample:
        raise HTTPException(404, f"Packet {packet_id} not found")
    if sample["provider"] != ins["provider"]:
        raise HTTPException(403, "That sample belongs to another provider")
    folder = next(PACKETS.glob(f"{packet_id}_*"))
    files = {p.name: p.read_bytes() for p in folder.iterdir() if p.suffix.lower() in claims.ALLOWED_EXT}
    row = _guard(claims.create_claim, s, files, ClaimType(sample["claim_type"]), "hospital", sample["hospital"],
                 sample["provider"], sample["policy_no"])
    _guard(claims.process, s, row)
    s.refresh(row)
    return claims.detail(s, row)
