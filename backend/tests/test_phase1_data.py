"""Phase 1 data-foundation checks: rule pack integrity, policy PDF pages, packets + ground truth."""
import csv
import json
from pathlib import Path

import pdfplumber
import yaml

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
PACKETS = ROOT / "data" / "packets"

CLAUSES = json.loads((APP / "policy" / "clauses.json").read_text(encoding="utf-8"))
RULES = yaml.safe_load((APP / "policy" / "rules.yaml").read_text(encoding="utf-8"))
CLAUSE_IDS = {c["clause_id"] for c in CLAUSES["clauses"]}


def truths():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(PACKETS.glob("p*/ground_truth.json"))]


def test_every_rule_cites_existing_clause():
    for r in RULES["rules"]:
        assert r["clause_id"] in CLAUSE_IDS, r["id"]
    for key in ("duplicate_clause_id", "unrelated_clause_id"):
        assert RULES["billing"][key] in CLAUSE_IDS
    assert RULES["los"]["clause_id"] in CLAUSE_IDS
    assert RULES["completeness"]["clause_id"] in CLAUSE_IDS


def test_policy_pdf_page_matches_clause_page():
    with pdfplumber.open(APP / "policy" / "policy.pdf") as pdf:
        for c in CLAUSES["clauses"]:
            text = pdf.pages[c["page"] - 1].extract_text()
            assert c["clause_id"] in text, c["clause_id"]
            assert c["text"][:40] in text.replace("\n", " "), c["clause_id"]


def test_csv_reference_data_loads():
    for name, n in (("los_guidelines.csv", 8), ("benchmarks.csv", 15)):
        rows = list(csv.DictReader((APP / "data" / name).open(encoding="utf-8")))
        assert len(rows) >= n
    for r in csv.DictReader((APP / "data" / "los_guidelines.csv").open(encoding="utf-8")):
        assert int(r["min_los"]) <= int(r["typical_los"]) <= int(r["max_los"])


def all_truths():
    """Discharge packets (p*) and pre-authorization packets (q*)."""
    return truths() + [json.loads(p.read_text(encoding="utf-8")) for p in sorted(PACKETS.glob("q*/ground_truth.json"))]


def test_all_discharge_and_preauth_packets_have_files_and_truth():
    ts = all_truths()
    assert len(truths()) == 22 and len(ts) == 27
    assert {t["claim_type"] for t in truths()} == {"discharge"} and {t["claim_type"] for t in ts[22:]} == {"preauth"}
    for t in ts:
        folder = PACKETS / t["folder"]
        for doc, fname in t["files"].items():
            assert (folder / fname).exists(), (t["packet_id"], doc)
        for doc in t["expected"]["missing_docs"]:
            assert doc not in t["files"]
        assert t["expected"]["recommendation"]


def test_policy_master_data_covers_all_packets():
    pol = {p["policy_no"] for p in json.loads((APP / "data" / "policies.json").read_text())["policies"]}
    hosp = {h["name"] for h in json.loads((APP / "data" / "hospitals.json").read_text())["hospitals"]}
    for t in all_truths():
        assert t["claim"]["policy_no"] in pol
        assert t["claim"]["hospital"] in hosp


def test_bill_totals_are_sum_of_lines():
    for t in truths():
        b = t["documents"].get("bill")
        if b:
            assert b["bill_total"] == sum(l["amount"] for l in b["bill_lines"]), t["packet_id"]


def test_hand_checked_money():
    by = {t["packet_id"]: t["expected"]["money"] for t in truths()}
    # p07: 102630 claimed, 1150 non-payable, 9000 room diff, 27413 proportionate -> 65067
    assert by["p07"]["claimed"] == 102630
    assert by["p07"]["payable"] == 65067
    # p01 clean: no deductions beyond non-payables (500 + 650)
    assert by["p01"]["claimed"] - by["p01"]["payable"] == 1150
    # p02: age 67 -> co-pay 10% on (claimed - 300 registration)
    p02 = by["p02"]
    assert p02["payable"] == p02["claimed"] - 300 - round((p02["claimed"] - 300) * 0.10)
    for pid in ("p03", "p04", "p05", "p06", "p08", "p09", "p14"):
        assert by[pid] is None


def test_planted_scenarios_are_actually_planted():
    by = {t["packet_id"]: t for t in truths()}
    assert by["p10"]["expected"]["duplicate_lines"]
    assert by["p10"]["expected"]["money"]["claimed"] > by["p01"]["expected"]["money"]["claimed"] - 1  # extra dup lines
    assert by["p12"]["documents"]["bill"]["patient_name"] != by["p12"]["documents"]["discharge_summary"]["patient_name"]
    assert by["p13"]["claim"]["room_type"] and by["p13"]["documents"]["discharge_summary"]["length_of_stay"] == 7
    assert by["p14"]["expected"]["duplicate_of"] == "p01"
    assert by["p15"]["files"]["bill"].endswith(".jpg")


def test_text_pdf_is_extractable():
    t = next(x for x in truths() if x["packet_id"] == "p07")
    with pdfplumber.open(PACKETS / t["folder"] / "bill.pdf") as pdf:
        text = pdf.pages[0].extract_text()
    assert "Rohan Mehta" in text and "102,630" in text


def test_guideline_table_has_evidence_rules_for_clinical_procedures():
    rows = {r["code"]: r for r in csv.DictReader((APP / "data" / "los_guidelines.csv").open(encoding="utf-8"))}
    assert "evidence" in next(iter(rows.values()))
    assert all(r["evidence"] for c, r in rows.items() if c != "LOS010")           # every clinical procedure has criteria to check
    assert rows["LOS010"]["evidence"] == ""                                       # elective rhinoplasty: handled by the exclusion rule