r"""Two upload sets for the demo patient Sakthi Barathan (see CREDENTIALS.md), written to sample_uploads/:

  sakthi_platinum_clean   Platinum policy ASR-HLT-26-0140, in-network hospital, room well inside the cap -> no flags, settles
  sakthi_silver_flawed    Silver policy ASR-HLT-26-0141: room above the Silver cap + duplicate bill lines -> errors

Same approach as generate_nila_sets.py: does NOT touch policies.json or data/packets. Run from backend/:

    .venv\Scripts\python ..\scripts\generate_sakthi_sets.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import generate_packets as gp  # noqa: E402
from app import llm  # noqa: E402
from app.config import settings  # noqa: E402
from app.extract.classify import heuristic  # noqa: E402
from app.extract.extract import FIELDS, _norm, build_messages  # noqa: E402
from app.extract.ingest import load  # noqa: E402

gp.OUT = gp.ROOT / "sample_uploads"

COMMON = dict(patient="Sakthi Barathan", dob="1994-01-15", gender="M", inception="2025-12-01", proc="appendectomy",
              nights=3, room="semi-private", rate=4000, payable=False)
SETS = [
    gp.S("s01", "sakthi_platinum_clean", "Clean appendectomy on the Platinum plan: in network, room within the cap, all four documents",
         policy="ASR-HLT-26-0140", hospital=gp.H1, adm="2026-11-18", **COMMON),
    gp.S("s02", "sakthi_silver_flawed", "Silver plan: room Rs.4000/day over the Rs.3000 cap, plus duplicate CBC and Pantoprazole lines",
         policy="ASR-HLT-26-0141", hospital=gp.H3, adm="2026-11-12", dup=["CBC", "Pantoprazole"],
         rec="PARTIAL", reviewer=True, flags=["DUPLICATE"], failed=["R06_ROOM_RENT", "R07_PROPORTIONATE"], **COMMON),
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
                                   "primed_from": "scripts/generate_sakthi_sets.py: ground truth of the generated document, not a model call",
                                   "response": response}, ensure_ascii=False, indent=1), encoding="utf-8")
        n += 1
    return n


for spec in SETS:
    truth = gp.build_packet(spec)
    folder = gp.OUT / truth["folder"]
    (folder / "ground_truth.json").unlink()          # the answer key is not something to upload
    print(truth["folder"], sorted(p.name for p in folder.iterdir()), "| cache entries written:", prime_cache(folder, truth))
