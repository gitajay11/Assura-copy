"""Create the demo accounts and the credentials document from ONE list, so they can never drift apart.

Writes:
  backend/app/data/hospital_users.json   one login per hospital       (salted PBKDF2 hashes only)
  backend/app/data/insurer_users.json    one login per insurance provider (salted PBKDF2 hashes only)
  CREDENTIALS.md                         the synthetic plaintext demo credentials, for people driving the demo

  backend\\.venv\\Scripts\\python scripts\\generate_users.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.auth import USER_FILES, hash_password  # noqa: E402

HOSPITALS = [   # login id, password, hospital name (must exist in hospitals.json)
    ("assura@sunrise.com", "Sunrise#2026", "Sunrise Multispeciality Hospital, Pune"),
    ("assura@lotuscare.com", "Lotus#2026", "Lotus Care Hospital, Bengaluru"),
    ("assura@medplus.com", "Medplus#2026", "MedPlus City Hospital, Hyderabad"),
    ("assura@greenvalley.com", "Greenvalley#2026", "Green Valley Nursing Home, Nashik"),
]
INSURERS = [    # login id, password, provider id (must exist in providers.json)
    ("assura@arogyashield.com", "ArogyaShield#2026", "arogya"),
    ("assura@jeevancare.com", "JeevanCare#2026", "jeevan"),
]
PATIENT_ACCOUNTS = [   # email, mobile, password, name, policy, what the seeded demo data shows for them
    ("anita.deshmukh@example.com", "9000000101", "Anita#2026", "Anita Deshmukh", ["ASR-HLT-24-0101", "ASR-HLT-24-0126"],
     "two policies, one with each insurer; 4 active claims, incl. a clean one (Sunrise) and a red-flagged one (Lotus) on the Jeevan Care policy"),
    ("suresh.iyer@example.com", "9000000102", "Suresh#2026", "Suresh Iyer", "ASR-HLT-21-0102",
     "1 completed claim (approved and settled, 10% co-pay applied)"),
    ("kavita.joshi@example.com", "9000000105", "Kavita#2026", "Kavita Joshi", "ASR-HLT-25-0105",
     "1 rejected claim (waiting period): sees the rule reasons with the policy clause and the reviewer's own note"),
    ("vikram.rao@example.com", "9000000104", "Vikram#2026", "Vikram Rao", "ASR-HLT-23-0104",
     "1 active claim waiting on the hospital for documents"),
    ("manoj.gupta@example.com", "9000000111", "Manoj#2026", "Manoj Gupta", "ASR-HLT-23-0111",
     "1 active claim: approved, settlement being prepared"),
    ("nila@example.com", "9000000130", "Nila#2026", "Nila", ["ASR-HLT-26-0130", "ASR-HLT-26-0131", "ASR-HLT-26-0132"],
     "three new policies, one per plan (Gold, Silver, Platinum) and no claims yet: raise one from the hospital portal"),
    ("sakthibarathan5504@gmail.com", "8825866402", "0987654321", "Sakthi Barathan", ["ASR-HLT-26-0140", "ASR-HLT-26-0141"],
     "a Platinum and a Silver policy, no claims yet: upload sample_uploads/sakthi_platinum_clean (settles cleanly) and sakthi_silver_flawed (raises errors)"),
]
PATIENTS = [    # tracking without signing in: policy number + date of birth
    ("ASR-HLT-22-0107", "1990-03-08", "Rohan Mehta", "Arogya Shield"),
    ("ASR-HLT-21-0102", "1959-02-09", "Suresh Iyer", "Jeevan Care"),
    ("ASR-HLT-24-0101", "1988-07-14", "Anita Deshmukh", "Arogya Shield"),
    ("ASR-HLT-26-0130", "1993-09-17", "Nila", "Arogya Shield"),
    ("ASR-HLT-26-0131", "1993-09-17", "Nila", "Jeevan Care"),
    ("ASR-HLT-26-0132", "1993-09-17", "Nila", "Arogya Shield"),
    ("ASR-HLT-26-0140", "2004-05-05", "Sakthi Barathan", "Arogya Shield"),
    ("ASR-HLT-26-0141", "2004-05-05", "Sakthi Barathan", "Jeevan Care"),
]

hospitals = {h["name"] for h in json.loads((ROOT / "backend/app/data/hospitals.json").read_text("utf-8"))["hospitals"]}
providers = {p["id"]: p for p in json.loads((ROOT / "backend/app/data/providers.json").read_text("utf-8"))["providers"]}
assert all(h in hospitals for _, _, h in HOSPITALS), "hospital name not in hospitals.json"
assert all(p in providers for _, _, p in INSURERS), "provider id not in providers.json"
assert len({u for u, _, _ in HOSPITALS + INSURERS}) == len(HOSPITALS + INSURERS), "login ids must be unique"
policies = {p["policy_no"]: p for p in json.loads((ROOT / "backend/app/data/policies.json").read_text("utf-8"))["policies"]}
as_list = lambda p: [p] if isinstance(p, str) else p
assert all(pol in policies and policies[pol]["holder_name"] == name for _, _, _, name, ps, _ in PATIENT_ACCOUNTS for pol in as_list(ps)), \
    "patient policy must exist and belong to that holder"
assert len({e for e, *_ in PATIENT_ACCOUNTS}) == len({m for _, m, *_ in PATIENT_ACCOUNTS}) == len(PATIENT_ACCOUNTS)
assert len({policies[p]["provider"] for *_, ps, _ in PATIENT_ACCOUNTS for p in as_list(ps)}) == 2, "demo patients must span both insurers"

USER_FILES["hospital"].write_text(json.dumps({"users": [
    {"login_id": u, "hospital": h, "password_hash": hash_password(p)} for u, p, h in HOSPITALS]}, indent=2), encoding="utf-8")
USER_FILES["insurer"].write_text(json.dumps({"users": [
    {"login_id": u, "provider": p, "password_hash": hash_password(pw)} for u, pw, p in INSURERS]}, indent=2), encoding="utf-8")

USER_FILES["patient"].write_text(json.dumps({"users": [
    {"login_id": e, "mobile": m, "patient_id": e.split("@")[0].replace(".", "-"), "name": n, "policies": as_list(pol),
     "password_hash": hash_password(pw)} for e, m, pw, n, pol, _ in PATIENT_ACCOUNTS]}, indent=2), encoding="utf-8")

rows = lambda items: "\n".join(items)
doc = f"""# Assura demo credentials

**Synthetic demo accounts only. Never reuse these anywhere real.** This file is generated by
`scripts/generate_users.py` from the same list that creates the accounts, so it always matches what works.
Passwords are stored in the app only as salted hashes; they appear in plaintext here so the demo can be driven.

Start the app with `.\\run.ps1 -Seed`, then open http://localhost:5173.

## Insurer console (one login per insurance provider)

Sign in at `/console/login`. Each login lands on that provider's own dashboard and can only see and act on claims
insured by that provider.

| Insurance provider | Login id | Password |
|---|---|---|
{rows(f"| {providers[p]['name']} | `{u}` | `{pw}` |" for u, pw, p in INSURERS)}

## Hospital portal (one login per hospital)

Sign in at `/hospital/login`. Each login lands on that hospital's own dashboard and can only see its own claims.

| Hospital | Login id | Password |
|---|---|---|
{rows(f"| {h} | `{u}` | `{p}` |" for u, p, h in HOSPITALS)}

## Patient portal (email or mobile number + password)

Sign in at `/patient/login` with **either** the email address **or** the mobile number, plus the password. After
signing in the patient sees only their own policies and claims, grouped as Active, Completed and Rejected. These
patients hold active policies with the two insurers and show different claim statuses once the demo data is seeded
(`.\\run.ps1 -Seed`).

| Patient | Email | Mobile | Password | Policy (insurer) | What they see |
|---|---|---|---|---|---|
{rows(f"| {n} | `{e}` | `{m}` | `{pw}` | {", ".join(f"`{p}` ({providers[policies[p]['provider']]['short']})" for p in as_list(pol))} | {what} |" for e, m, pw, n, pol, what in PATIENT_ACCOUNTS)}

## Claim tracking without signing in (no password)

Open `/track` and enter the policy number and the policy holder's date of birth.

| Policy number | Date of birth | Patient | Insurer |
|---|---|---|---|
{rows(f"| `{n}` | `{d}` | {name} | {ins} |" for n, d, name, ins in PATIENTS)}

## Other secrets (not in this file)

- `GROQ_API_KEY` lives only in `backend/.env` and must never be committed or pasted anywhere.
- `AUTH_SECRET` (in `backend/.env`) signs session tokens. The built-in default is for demos only; set your own for
  anything beyond that.
"""
(ROOT / "CREDENTIALS.md").write_text(doc, encoding="utf-8")
print("wrote", USER_FILES["hospital"].name, USER_FILES["insurer"].name, USER_FILES["patient"].name, "CREDENTIALS.md")
