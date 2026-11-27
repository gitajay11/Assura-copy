"""Reset the demo database and (optionally) pre-load synthetic claims.

Run from D:\\Assura\\backend:   .venv\\Scripts\\python ..\\scripts\\seed_demo.py [--empty | --all]

Default seeds every packet except p03 and p07, which are left for live submission during the demo.
Works offline from backend/llm_cache; with a Groq key it would call the API only on a cache miss.
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlmodel import Session  # noqa: E402

from app import claims, models  # noqa: E402
from app.config import settings  # noqa: E402
from app.engine.refdata import load  # noqa: E402
from app.schemas import ClaimType  # noqa: E402

PACKETS = ROOT / "data" / "packets"
LIVE = {"p03", "p07", "p18", "p19", "q01"}   # left for live submission in the demo walkthrough (q01 = a clean pre-authorization)
OVERDUE_DAYS = {"p04": 3, "p09": 1, "q02": 2}   # claims pushed past their SLA so the tracker shows a delay reason
# reviewer actions that give the dashboard a finished claim of each kind
FINISH = {"p02": ("approve", True, ""), "p08": ("reject", False, ""),
          "p11": ("approve", False, ""),    # approved, settlement still pending (an "active" claim for the patient)
          "p05": ("reject", False,           # the reviewer's own words for the patient, shown in their portal
                  "Your cataract surgery took place about 16 months after your policy started, and this policy has a "
                  "24-month waiting period for cataract surgery. You can claim for this treatment from 1 June 2027. "
                  "If you think this is wrong, please contact your hospital or Arogya Shield's helpline."),
          "q05": ("approve", False, "")}     # a pre-authorization that has been authorised


def reset() -> None:
    models.engine.dispose()
    db = models.engine.url.database
    if db and Path(db).exists():
        Path(db).unlink()
    shutil.rmtree(settings.uploads_dir, ignore_errors=True)
    models.init_db()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--empty", action="store_true", help="only reset, load nothing")
    ap.add_argument("--all", action="store_true", help="also load the live-demo packets")
    a = ap.parse_args()
    reset()
    print("database and uploads reset")
    if a.empty:
        return
    with Session(models.engine) as s:
        for folder in sorted(PACKETS.glob("[pq]??_*")):
            pid = folder.name[:3]
            if pid in LIVE and not a.all:
                continue
            files = {p.name: p.read_bytes() for p in folder.iterdir() if p.suffix.lower() in claims.ALLOWED_EXT}
            truth = json.loads((folder / "ground_truth.json").read_text(encoding="utf-8"))
            claim = truth["claim"]
            row = claims.create_claim(s, files, ClaimType(truth["claim_type"]), submitted_by=claim["hospital"],
                                      provider=load().policies[claim["policy_no"]]["provider"],
                                      declared_policy_no=claim["policy_no"])
            claims.process(s, row)
            note = ""
            if pid in FINISH:
                action, settle, patient_note = FINISH[pid]
                claims.decide(s, row, action, "Demo reviewer", "seeded", patient_note=patient_note, confirm_high_risk=True)
                if settle:
                    claims.settle(s, row)
                note = f" -> {action}"
            if pid in OVERDUE_DAYS:
                row.sla_due_at = datetime.now(timezone.utc) - timedelta(days=OVERDUE_DAYS[pid], hours=3)
                s.add(row)
                s.commit()
                note += f" (overdue {OVERDUE_DAYS[pid]}d)"
            print(f"  claim {row.id}: {pid} {truth['claim_type']} {row.state}{note}")
    print("done. Live-demo packets: " + ", ".join(sorted(LIVE)))


if __name__ == "__main__":
    main()
