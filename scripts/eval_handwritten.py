r"""Score the vision model on the handwritten sets from generate_handwritten_sets.py.

    backend\.venv\Scripts\python scripts\eval_handwritten.py            # uses the LLM cache, calls Groq on a miss
    backend\.venv\Scripts\python scripts\eval_handwritten.py --offline  # cache only

Per set it prints every field: expected value, what was read, confidence, and OK/WRONG; then a summary per level.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from app import llm  # noqa: E402
from app.config import settings  # noqa: E402
from app.extract.pipeline import process_packet  # noqa: E402
from eval_extraction import norm, same, score_lines  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--sets", default="hw01_neat,hw02_medium,hw03_messy")
    a = ap.parse_args()
    if a.offline:
        settings.llm_offline = True
    truth = json.loads((ROOT / "data" / "handwritten_truth.json").read_text(encoding="utf-8"))["documents"]
    summary = []
    for name in a.sets.split(","):
        pe = process_packet(ROOT / "sample_uploads" / name)
        print(f"\n=== {name}  (docs read: {sorted(pe.docs)}; failed files: {pe.failed_files})")
        tot = ok = 0
        for dtype, fields in truth.items():
            d = pe.docs.get(dtype)
            for k, tv in fields.items():
                if k == "bill_lines":
                    continue
                if isinstance(tv, list):                     # medications: one scored item per row
                    for row in tv:
                        tot += 1
                        key = norm(row["name"])
                        names = [g["name"] for g in d.items] if d else []
                        good = any(key[:6] in norm(g) or norm(g)[:6] in key for g in names)
                        ok += good
                        print(f"  {'OK   ' if good else 'WRONG'} {dtype}.{k}: expected {row['name']!r}; read {names}")
                    continue
                f = d.fields.get(k) if d else None
                gv = f.value if f else None
                good = same(k, tv, gv)
                tot += 1
                ok += good
                print(f"  {'OK   ' if good else 'WRONG'} {dtype}.{k}: expected {tv!r}; read {gv!r}  conf={f.confidence if f else 0:.2f}")
        m = c = n = 0
        if "bill" in pe.docs:
            tl = truth["bill"]["bill_lines"]
            n = len(tl)
            m, c = score_lines([{**t, "category": ""} for t in tl], pe.docs["bill"].bill_lines)
            got = [(l.description, l.amount) for l in pe.docs["bill"].bill_lines]
            print(f"  bill lines matched {m}/{n}; read {got}")
        summary.append((name, ok, tot, m, n))
    print("\n=== summary (fields right / lines matched) ===")
    for name, ok, tot, m, n in summary:
        print(f"{name:<12} fields {ok}/{tot} = {ok / tot:.0%}   bill lines {m}/{n}")
    print(f"LLM calls={llm.stats['calls']} cache_hits={llm.stats['cache_hits']} retries={llm.stats['retries']} fallbacks={llm.stats['fallbacks']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
