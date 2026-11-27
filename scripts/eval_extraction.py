"""Score extraction against ground truth.

  backend/.venv/Scripts/python scripts/eval_extraction.py                 # all packets (uses LLM cache)
  backend/.venv/Scripts/python scripts/eval_extraction.py --packets p01,p07
  backend/.venv/Scripts/python scripts/eval_extraction.py --offline       # cache only, never call the API
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import llm  # noqa: E402
from app.config import settings  # noqa: E402
from app.extract.pipeline import process_packet  # noqa: E402

FREE_TEXT = {"diagnosis", "procedure"}
PRESENCE_ONLY = {"los_justification"}  # compare null vs non-null; wording is free text


def norm(v) -> str:
    return re.sub(r"[^a-z0-9]", "", str(v).lower())


def same(name: str, truth, got) -> bool:
    if name in PRESENCE_ONLY:
        return (truth is None) == (got is None)
    if truth is None or got is None:
        return truth is None and got is None
    if isinstance(truth, (int, float)) and not isinstance(truth, bool):
        try:
            return abs(float(got) - float(truth)) <= 0.5
        except (TypeError, ValueError):
            return False
    if name in FREE_TEXT:
        a, b = norm(truth), norm(got)
        return a == b or a in b or b in a
    return norm(truth) == norm(got)


def score_lines(truth_lines, got_lines):
    pool = Counter((norm(l.description), round(l.amount)) for l in got_lines)
    by_key = {}
    for l in got_lines:
        by_key.setdefault((norm(l.description), round(l.amount)), []).append(l)
    matched = cat_ok = 0
    for t in truth_lines:
        k = (norm(t["description"]), round(t["amount"]))
        if pool[k] > 0:
            pool[k] -= 1
            matched += 1
            if by_key[k].pop(0).category == t["category"]:
                cat_ok += 1
    return matched, cat_ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--packets", default="")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--min", type=float, default=0.90, help="required field accuracy on clean packets")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    if a.offline:
        settings.llm_offline = True

    want = {p.strip() for p in a.packets.split(",") if p.strip()}
    truths = [json.loads(p.read_text(encoding="utf-8"))
              for p in sorted((ROOT / "data" / "packets").glob("[pq]*/ground_truth.json"))]
    truths = [t for t in truths if not want or t["packet_id"] in want]

    tot = ok = 0
    clean_tot = clean_ok = 0
    lines_tot = lines_ok = cat_ok_tot = 0
    doc_tot = doc_ok = 0
    conf_ok, conf_bad = [], []
    print(f"{'packet':<6} {'fields':>9} {'lines':>9} {'cats':>9}  {'overall conf':>12}  notes")
    for t in truths:
        try:
            pe = process_packet(ROOT / "data" / "packets" / t["folder"])
        except llm.LLMUnavailable as e:
            print(f"{t['packet_id']:<6} SKIPPED: {e}")
            continue
        p_tot = p_ok = 0
        wrong = []
        exp_docs = set(t["files"])
        doc_tot += len(exp_docs)
        doc_ok += len(exp_docs & set(pe.docs))
        for dtype, truth_fields in t["documents"].items():
            d = pe.docs.get(dtype)
            if not d:
                p_tot += len([k for k in truth_fields if k != "bill_lines"])
                continue
            for k, tv in truth_fields.items():
                if k == "bill_lines":
                    continue
                if isinstance(tv, list):          # prescription medications / lab tests: one scored item per row
                    for row in tv:
                        p_tot += 1
                        key = norm(row["name"])
                        good = any(key in norm(g["name"]) or norm(g["name"]) in key for g in d.items)
                        p_ok += good
                        (conf_ok if good else conf_bad).append(0.9 if good else 0.0)
                        if not good:
                            wrong.append(f"{dtype}.{k}: row {row['name']!r} not found in {[g['name'] for g in d.items]}")
                    continue
                f = d.fields.get(k)
                gv = f.value if f else None
                p_tot += 1
                good = same(k, tv, gv)
                p_ok += good
                (conf_ok if good else conf_bad).append(f.confidence if f else 0.0)
                if not good:
                    wrong.append(f"{dtype}.{k}: expected {tv!r} got {gv!r}")
        m = c = 0
        n_truth = 0
        if "bill" in t["documents"] and "bill" in pe.docs:
            tl = t["documents"]["bill"]["bill_lines"]
            n_truth = len(tl)
            m, c = score_lines(tl, pe.docs["bill"].bill_lines)
        lines_tot += n_truth
        lines_ok += m
        cat_ok_tot += c
        confs = [f.confidence for f in pe.claim.fields]
        oc = min(confs) if confs else 0.0
        tot += p_tot
        ok += p_ok
        if not t["expected"]["expect_low_confidence"]:
            clean_tot += p_tot
            clean_ok += p_ok
        print(f"{t['packet_id']:<6} {p_ok:>4}/{p_tot:<4} {m:>4}/{n_truth:<4} {c:>4}/{n_truth:<4}  {oc:>12.2f}  "
              f"conflicts={[c_.field for c_ in pe.conflicts]}")
        for w in wrong:
            print("        x", w)
        if a.verbose:
            for dtype, d in pe.docs.items():
                for n in d.notes:
                    print(f"        . {dtype}: {n}")

    if not tot:
        print("nothing scored")
        return 1
    avg = lambda xs: sum(xs) / len(xs) if xs else float("nan")  # noqa: E731
    acc = ok / tot
    clean_acc = clean_ok / clean_tot if clean_tot else float("nan")
    print("\n=== summary ===")
    print(f"field accuracy (all packets)        : {acc:.1%}  ({ok}/{tot})")
    print(f"field accuracy (excl. scanned p15)  : {clean_acc:.1%}  ({clean_ok}/{clean_tot})")
    print(f"doc classification                  : {doc_ok}/{doc_tot}")
    print(f"bill lines matched (desc+amount)    : {lines_ok}/{lines_tot}")
    print(f"bill line category accuracy         : {cat_ok_tot}/{lines_ok if lines_ok else 0}")
    print(f"mean confidence  correct / wrong    : {avg(conf_ok):.2f} / {avg(conf_bad):.2f}")
    print(f"LLM calls={llm.stats['calls']} cache_hits={llm.stats['cache_hits']} retries={llm.stats['retries']} "
          f"fallbacks={llm.stats['fallbacks']}")
    return 0 if clean_acc >= a.min else 2


if __name__ == "__main__":
    sys.exit(main())
