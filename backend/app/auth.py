"""Authentication for the hospital portal and the insurer console.

Salted PBKDF2 password hashes + HMAC-signed, expiring session tokens (stdlib only). Each token carries a role
("hospital" or "insurer") and a subject (the hospital name / the insurance provider id); a token of one role is
rejected by the other role's endpoints. The identity used by every protected endpoint comes from the verified token,
never from a client-supplied value.

Demo-grade scope: one account per hospital and per provider, no lockout, no refresh tokens.
"""
import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from contextlib import nullcontext
from functools import lru_cache
from pathlib import Path
from typing import Optional

from fastapi import Depends, HTTPException, Header

from .config import settings
from .models import get_session

DATA = Path(__file__).resolve().parent / "data"
USER_FILES = {"hospital": DATA / "hospital_users.json", "insurer": DATA / "insurer_users.json",
              "patient": DATA / "patient_users.json"}
SUBJECT_KEY = {"hospital": "hospital", "insurer": "provider"}   # which field of a user record is the token subject
ITERATIONS = 120_000


# ------------------------------------------------------------------ passwords
def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt = salt or secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2${ITERATIONS}${salt.hex()}${h.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt, want = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iters))
        return hmac.compare_digest(got.hex(), want)
    except (ValueError, AttributeError):
        return False


class IdentifierError(ValueError):
    """The login id is not in a valid format (as opposed to: valid format, wrong credentials)."""


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


def normalize_identifier(raw: str) -> str:
    """Patients sign in with an email address or an Indian mobile number. Returns the canonical form
    (lower-case email, or the bare 10-digit mobile) or raises IdentifierError with a user-facing message."""
    s = (raw or "").strip()
    if not s:
        raise IdentifierError("Enter your email address or mobile number")
    if "@" in s:
        if not _EMAIL.match(s) or len(s) > 254:
            raise IdentifierError("Enter a valid email address, for example name@example.com")
        return s.lower()
    digits = re.sub(r"[\s\-()]", "", s)
    if not re.fullmatch(r"\+?\d+", digits):
        raise IdentifierError("Enter a valid email address or a 10-digit mobile number")
    digits = digits.lstrip("+")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise IdentifierError("Enter a valid 10-digit mobile number (it starts with 6, 7, 8 or 9)")
    return digits


@lru_cache(maxsize=None)
def users(role: str = "hospital") -> dict[str, dict]:
    data = json.loads(USER_FILES[role].read_text(encoding="utf-8"))["users"]
    idx = {u["login_id"].lower(): u for u in data}
    if role == "patient":                      # a patient can sign in with the email OR the registered mobile number
        idx.update({u["mobile"]: u for u in data})
    return idx


# ------------------------------------------------------------------ patient sign-up (accounts kept in the database)
def _account_record(key: Optional[str] = None, patient_id: Optional[str] = None, s=None) -> Optional[dict]:
    """A database account shaped like a patient_users.json record (new accounts own no policies yet), or None."""
    from sqlmodel import Session, select
    from . import models                      # looked up at call time so tests can swap the engine
    q = select(models.PatientAccount)
    q = q.where(models.PatientAccount.patient_id == patient_id) if patient_id else \
        q.where((models.PatientAccount.email == key) | (models.PatientAccount.mobile == key))
    with (nullcontext(s) if s else Session(models.engine)) as s:
        a = s.exec(q).first()
    if not a:
        return None
    return dict(patient_id=a.patient_id, login_id=a.email, mobile=a.mobile, name=f"{a.first_name} {a.last_name}",
                password_hash=a.password_hash, policies=[])


def _with_purchased(u: dict, s) -> dict:
    """The account plus any policies the patient bought in the portal (a copy: the cached seed record is never changed)."""
    from . import purchase
    return {**u, "policies": list(u["policies"]) + purchase.owned(s, u["patient_id"])}


_NAME = re.compile(r"^[A-Za-z][A-Za-z .'\-]{0,49}$")


def validate_signup(first: str, last: str, mobile: str, email: str, password: str, confirm: str) -> tuple[str, str, str, str]:
    """Returns (first, last, canonical mobile, canonical email) or raises ValueError with a user-facing message."""
    first, last = (first or "").strip(), (last or "").strip()
    if not first:
        raise ValueError("Enter your first name")
    if not last:
        raise ValueError("Enter your last name")
    if not _NAME.match(first) or not _NAME.match(last):
        raise ValueError("Names can use letters, spaces, dots, hyphens and apostrophes only")
    if "@" in (mobile or ""):
        raise ValueError("Enter a valid 10-digit mobile number (it starts with 6, 7, 8 or 9)")
    if "@" not in (email or ""):
        raise ValueError("Enter a valid email address, for example name@example.com")
    try:
        m, e = normalize_identifier(mobile), normalize_identifier(email)
    except IdentifierError as err:
        raise ValueError(str(err))
    if not password:
        raise ValueError("Enter a password")
    if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("Password must be at least 8 characters with a letter and a number")
    if len(password) > 128:
        raise ValueError("Password is too long")
    if password != confirm:
        raise ValueError("The two passwords do not match")
    return first, last, m, e


def account_exists(email: str, mobile: str) -> bool:
    return email in users("patient") or mobile in users("patient") or bool(_account_record(key=email) or _account_record(key=mobile))


_DUMMY = hash_password("not-a-real-password", b"\x00" * 16)


def authenticate(login_id: str, password: str, role: str = "hospital") -> Optional[dict]:
    """Returns the user record on success. Always spends one hash so unknown ids are not detectable by timing.
    For patients a malformed id raises IdentifierError (the caller turns that into a 400 with a helpful message)."""
    key = normalize_identifier(login_id) if role == "patient" else (login_id or "").strip().lower()
    u = users(role).get(key)
    if u is None and role == "patient":
        u = _account_record(key=key)
    ok = verify_password(password or "", u["password_hash"] if u else _DUMMY)
    return u if (u and ok) else None


# ------------------------------------------------------------------ tokens
def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sign(body: str) -> str:
    return _b64(hmac.new(settings.auth_secret.encode(), body.encode(), hashlib.sha256).digest())


def make_token(subject: str, login_id: str, role: str = "hospital", now: Optional[float] = None) -> str:
    exp = (now if now is not None else time.time()) + settings.token_ttl_hours * 3600
    body = _b64(json.dumps({"role": role, "sub": subject, "u": login_id, "exp": exp}).encode())
    return f"{body}.{_sign(body)}"


def read_token(token: str, now: Optional[float] = None) -> Optional[dict]:
    try:
        body, sig = token.split(".")
        if not hmac.compare_digest(sig, _sign(body)):
            return None
        p = json.loads(_unb64(body))
        if p["exp"] < (now if now is not None else time.time()):
            return None
        return p
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def _verified(authorization: str, role: str) -> dict:
    scheme, _, token = authorization.partition(" ")
    p = read_token(token) if scheme.lower() == "bearer" else None
    if not p or p.get("role") != role:
        raise HTTPException(401, "Please sign in again", headers={"WWW-Authenticate": "Bearer"})
    return p


def current_hospital(authorization: str = Header(default="")) -> str:
    """FastAPI dependency: the signed-in hospital's name, or 401."""
    return _verified(authorization, "hospital")["sub"]


def patient_policy_numbers(patient_id: str) -> list[str]:
    u = next((x for x in users("patient").values() if x["patient_id"] == patient_id), None) or _account_record(patient_id=patient_id)
    return _with_purchased(u)["policies"] if u else []


def current_patient(authorization: str = Header(default=""), s=Depends(get_session)) -> dict:
    """FastAPI dependency: the signed-in patient's account record (name, policies...), or 401."""
    p = _verified(authorization, "patient")
    # the endpoint's own session (FastAPI makes one per request), so a request opens one database connection, not two
    u = next((x for x in users("patient").values() if x["patient_id"] == p["sub"]), None) or _account_record(patient_id=p["sub"], s=s)
    if u:
        return _with_purchased(u, s)
    raise HTTPException(401, "Please sign in again", headers={"WWW-Authenticate": "Bearer"})


def claim_viewer(authorization: str = Header(default="")) -> dict:
    """FastAPI dependency for the claim status page: any valid token, whatever its role (the endpoint then checks that this
    viewer is entitled to the claim). A "track" token comes from the policy-number + date-of-birth lookup."""
    scheme, _, token = authorization.partition(" ")
    p = read_token(token) if scheme.lower() == "bearer" else None
    if not p or p.get("role") not in ("track", "patient", "insurer", "hospital"):
        raise HTTPException(401, "Enter your policy number and date of birth on Track my claim to see this claim",
                            headers={"WWW-Authenticate": "Bearer"})
    return p


def current_insurer(authorization: str = Header(default="")) -> dict:
    """FastAPI dependency: {'provider': <provider id>, 'login_id': ...} of the signed-in insurer, or 401."""
    p = _verified(authorization, "insurer")
    return {"provider": p["sub"], "login_id": p["u"]}
