r"""Demo patient AJAYKUMAR A (see CREDENTIALS.md): the account, one policy per plan and insurer, and eight upload sets
written to sample_uploads/: a clean and a flawed discharge claim for each of Gold, Silver and Platinum, plus a clean and a
flawed pre-authorization.

Same approach as generate_nila_sets.py for the documents. Unlike it, this script also adds the patient and the six policies
to backend/app/data (idempotent), so one command sets the whole thing up. Run from backend/:

    .venv\Scripts\python ..\scripts\generate_ajay_sets.py

Restart the backend afterwards so it re-reads the user and policy files.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import generate_extra_packets as gx  # noqa: E402
import generate_packets as gp  # noqa: E402
from app import llm  # noqa: E402
from app.config import settings  # noqa: E402
from app.extract.classify import heuristic  # noqa: E402
from app.extract.extract import FIELDS, _norm, build_messages  # noqa: E402
from app.extract.ingest import load  # noqa: E402

gp.OUT = gp.ROOT / "sample_uploads"

PATIENT = dict(name="AJAYKUMAR A", email="ajaystark01@gmail.com", mobile="9000000150", password="0987654321",
               dob="1995-03-12", gender="M", patient_id="ajaykumar-a")
# one policy per plan and insurer: Gold / Silver / Platinum, each with Arogya Shield and Jeevan Care
PLANS = [("Assura Shield Gold", 500000), ("Assura Shield Silver", 300000), ("Assura Shield Platinum", 1000000)]
POLICIES = [(f"ASR-HLT-26-{150 + i * 2 + j:04d}", prov, plan, si)
            for i, (plan, si) in enumerate(PLANS) for j, prov in enumerate(("arogya", "jeevan"))]
NO = {(plan, prov): no for no, prov, plan, _ in POLICIES}


def save(path: Path, obj) -> None:
    """Write JSON in two-space layout, keeping the line endings the file already has (so git shows only the new entries)."""
    crlf = b"\r\n" in path.read_bytes()
    text = json.dumps(obj, indent=2, ensure_ascii=False)
    path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))


def provision() -> None:
    """Add the patient and the six policies to the data files (safe to run again: existing entries are left as they are)."""
    from app import auth
    data = Path(settings.llm_cache_dir).parent / "app" / "data"
    pol = json.loads((data / "policies.json").read_text(encoding="utf-8"))
    have = {p["policy_no"] for p in pol["policies"]}
    for no, prov, plan, si in POLICIES:
        if no not in have:
            pol["policies"].append(dict(policy_no=no, provider=prov, holder_name=PATIENT["name"], dob=PATIENT["dob"],
                                        gender=PATIENT["gender"], plan=plan, inception_date="2025-12-01",
                                        period_start="2026-06-01", period_end="2027-05-31", sum_insured=si,
                                        si_utilized=0, declared_ped=[]))
    save(data / "policies.json", pol)
    usr = json.loads((data / "patient_users.json").read_text(encoding="utf-8"))
    entry = dict(login_id=PATIENT["email"], mobile=PATIENT["mobile"], patient_id=PATIENT["patient_id"], name=PATIENT["name"],
                 policies=[p[0] for p in POLICIES], password_hash=auth.hash_password(PATIENT["password"]))
    users = [u for u in usr["users"] if u["login_id"] != PATIENT["email"]]
    old = next((u for u in usr["users"] if u["login_id"] == PATIENT["email"]), None)
    if old:
        entry["password_hash"] = old["password_hash"] if auth.verify_password(PATIENT["password"], old["password_hash"]) else entry["password_hash"]
    usr["users"] = users + [entry]
    save(data / "patient_users.json", usr)
    print("patient + policies written:", [p[0] for p in POLICIES])


COMMON = dict(patient=PATIENT["name"], dob=PATIENT["dob"], gender=PATIENT["gender"], inception="2025-12-01",
              proc="appendectomy", nights=3, room="semi-private", payable=False)
# Room-rent cap per day is 1% of the sum insured (Gold 5,000, Silver 3,000) and 1.5% on Platinum (15,000).
SETS = [
    gp.S("a01", "ajay_gold_clean", "Clean appendectomy on the Gold plan: in network, room Rs.4000/day inside the Rs.5000 cap, all four documents",
         policy=NO["Assura Shield Gold", "arogya"], hospital=gp.H1, adm="2026-11-16", rate=4000, **COMMON),
    gp.S("a02", "ajay_gold_flawed", "Gold plan (Jeevan Care): room Rs.7000/day over the Rs.5000 cap, plus duplicate CBC and Pantoprazole lines",
         policy=NO["Assura Shield Gold", "jeevan"], hospital=gp.H3, adm="2026-11-09", rate=7000, dup=["CBC", "Pantoprazole"],
         rec="PARTIAL", reviewer=True, flags=["DUPLICATE"], failed=["R06_ROOM_RENT", "R07_PROPORTIONATE"], **COMMON),
    gp.S("a03", "ajay_silver_clean", "Clean appendectomy on the Silver plan: in network, room Rs.2500/day inside the Rs.3000 cap, all four documents",
         policy=NO["Assura Shield Silver", "jeevan"], hospital=gp.H1, adm="2026-11-18", rate=2500, **COMMON),
    gp.S("a04", "ajay_silver_flawed", "Silver plan (Arogya Shield): room Rs.4500/day over the Rs.3000 cap, plus duplicate CBC and Pantoprazole lines",
         policy=NO["Assura Shield Silver", "arogya"], hospital=gp.H3, adm="2026-11-11", rate=4500, dup=["CBC", "Pantoprazole"],
         rec="PARTIAL", reviewer=True, flags=["DUPLICATE"], failed=["R06_ROOM_RENT", "R07_PROPORTIONATE"], **COMMON),
    gp.S("a05", "ajay_platinum_clean", "Clean appendectomy on the Platinum plan: in network, room Rs.6000/day well inside the Rs.15000 cap, all four documents",
         policy=NO["Assura Shield Platinum", "arogya"], hospital=gp.H1, adm="2026-11-20", rate=6000, **COMMON),
    gp.S("a06", "ajay_platinum_flawed", "Platinum plan (Jeevan Care): room Rs.18000/day over the Rs.15000 cap, plus duplicate CBC and Pantoprazole lines",
         policy=NO["Assura Shield Platinum", "jeevan"], hospital=gp.H3, adm="2026-11-13", rate=18000, dup=["CBC", "Pantoprazole"],
         rec="PARTIAL", reviewer=True, flags=["DUPLICATE"], failed=["R06_ROOM_RENT", "R07_PROPORTIONATE"], **COMMON),
    # pre-authorizations: only the pre-authorization form and the ID proof exist before treatment
    gp.S("a07", "ajay_preauth_clean", "Pre-authorization, clean appendectomy on the Gold plan, in network",
         policy=NO["Assura Shield Gold", "arogya"], hospital=gp.H1, adm="2026-12-06", rate=4000, docs=["preauth_form", "id_proof"],
         rec="APPROVE", reviewer=False, **COMMON),
    gp.S("a08", "ajay_preauth_waiting_period", "Pre-authorization for cataract inside the Gold plan's 24-month waiting period -> reject",
         policy=NO["Assura Shield Gold", "jeevan"], hospital=gp.H1, adm="2026-12-08", rate=3000, docs=["preauth_form", "id_proof"],
         rec="REJECT", reviewer=True, failed=["R04_SPECIFIC_WAIT"], **{**COMMON, "proc": "cataract", "nights": 1}),
]


def prime_cache(folder: Path, truth: dict) -> int:
    """Write the extraction answers a faithful reader would give for these documents into the LLM cache.

    The documents were just generated from `truth`, so the answers are exactly right by construction. Without this
    the app would need a Groq key to read brand-new documents (a cache miss with no key is an HTTP 503). Each entry
    is marked `primed_from`, so it is never mistaken for a recorded model answer."""
    n = 0
    for f in sorted(folder.glob("*.pdf")):
        src = load(f)
        dt, _ = heuristic(src.text)
        values = truth["documents"][dt.value]
        lines = src.text.splitlines()
        fields = {}
        for name in FIELDS[dt]:
            v = values.get(name)
            quote = next((ln.strip() for ln in lines if v is not None and _norm(str(v if not isinstance(v, float) or not v.is_integer() else int(v))) in _norm(ln)), "")
            fields[name] = {"value": v, "confidence": 0.99 if v is not None else 1.0, "snippet": quote}
        response = {"fields": fields}
        if "bill_lines" in values:
            response["bill_lines"] = values["bill_lines"]
        messages, vision = build_messages(dt, src)
        assert not vision
        key = llm.cache_key(settings.groq_text_model, messages)
        out = Path(settings.llm_cache_dir) / f"{key}.json"
        out.write_text(json.dumps({"model_requested": settings.groq_text_model, "model_used": settings.groq_text_model,
                                   "primed_from": "scripts/generate_ajay_sets.py: ground truth of the generated document, not a model call",
                                   "response": response}, ensure_ascii=False, indent=1), encoding="utf-8")
        n += 1
    return n


provision()
for spec in SETS:
    truth = gp.build_packet(spec)
    folder = gp.OUT / truth["folder"]
    if spec["docs"] == ["preauth_form", "id_proof"]:     # a pre-authorization also carries the doctor's notes and a lab report,
        gx.add_clinical_docs(folder, truth, spec, "cataract" if spec["proc"] == "cataract" else "appendectomy", rx="pdf", lab=True)
    (folder / "ground_truth.json").unlink()          # the answer key is not something to upload
    print(truth["folder"], sorted(p.name for p in folder.iterdir()), "| cache entries written:", prime_cache(folder, truth))
