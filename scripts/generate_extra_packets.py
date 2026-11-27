"""Extra synthetic packets for the capabilities added after the first 16:

  p17  appendectomy whose clinical notes never show why surgery was needed      -> MEDICAL_NECESSITY flag, query
  p18  complete multi-format packet: handwritten prescription (JPG), lab report, policy schedule -> clean approve
  p19  bill has a drug that is not on the prescription                           -> BILLING flag
  p20  policy schedule shows a different sum insured than the insurer's record   -> MISMATCH flag, query
  q01-q05  PRE-AUTHORIZATION requests (preauth form + ID + prescription + lab report), incl. missing document,
           waiting period, non-network hospital and a co-pay case

Existing packets p01-p16 are NOT regenerated (so their cached LLM answers stay valid). Run from D:\\Assura\\backend:

    .venv\\Scripts\\python ..\\scripts\\generate_extra_packets.py
"""
import copy
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_packets as gp  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.platypus import Spacer, Table, TableStyle  # noqa: E402

OUT = gp.OUT
FONTS = Path(r"C:\Windows\Fonts")

# ----------------------------------------------------------------- clinical content (appendectomy / cataract)
CLINICAL = {
    "appendectomy": dict(
        dx="Acute appendicitis - right iliac fossa pain with fever",
        meds=[("Inj. Ceftriaxone", "1 g IV", "twice daily"), ("Inj. Pantoprazole", "40 mg IV", "once daily"),
              ("Inj. Ondansetron", "4 mg IV", "as needed"), ("Inj. Tramadol", "50 mg IV", "as needed"),
              ("IV Normal Saline", "500 ml", "continuous")],
        tests=[("WBC count", "15.2", "x10^3/uL", "4.0 - 11.0", "High"), ("CRP", "62", "mg/L", "< 5", "High"),
               ("USG Abdomen", "Inflamed non-compressible appendix 9 mm", "", "", "Abnormal")],
        impression="Findings consistent with acute appendicitis."),
    "cataract": dict(
        dx="Senile cataract right eye - gradual diminution of vision",
        meds=[("Eye drops Moxifloxacin 0.5%", "1 drop", "four times daily"),
              ("Eye drops Prednisolone 1%", "1 drop", "three times daily")],
        tests=[("Visual acuity right eye", "6/60", "", "6/6", "Low"), ("Blood glucose (RBS)", "98", "mg/dL", "70 - 140", "Normal")],
        impression="Visually significant cataract, right eye."),
}


def _doctor(spec):
    return "Dr. A. Kapoor"


# ----------------------------------------------------------------- document writers
def write_prescription_pdf(path, spec, c):
    story = [gp.P(spec["hospital"], "Title"), gp.P("PRESCRIPTION", "Heading2"), Spacer(1, 3 * mm),
             gp.kv_table([["Patient", spec["patient"], "Date", spec["adm"]],
                          ["Doctor", _doctor(spec), "Policy No", spec["policy"]]]), Spacer(1, 4 * mm),
             gp.P("Diagnosis", "Heading3"), gp.P(c["dx"]), gp.P("Rx", "Heading3")]
    story += [gp.P(f"{i}. {n} {d} {f}") for i, (n, d, f) in enumerate(c["meds"], 1)]
    story += [Spacer(1, 6 * mm), gp.P(f"Signature: {_doctor(spec)}")]
    gp.render(path, story)


def write_prescription_jpg(path, spec, c, seed):
    """A doctor's pad: printed letterhead, hand-written body (Ink Free), slightly rotated and noisy like a phone photo."""
    rng = random.Random(seed)
    W, H = 1000, 1300
    img = Image.new("RGB", (W, H), (250, 247, 238))
    d = ImageDraw.Draw(img)
    head = ImageFont.truetype(str(FONTS / "arialbd.ttf"), 34)
    small = ImageFont.truetype(str(FONTS / "arial.ttf"), 24)
    hand = ImageFont.truetype(str(FONTS / "Inkfree.ttf"), 42)
    d.text((60, 40), spec["hospital"], font=head, fill=(40, 40, 90))
    d.text((60, 90), "PRESCRIPTION  |  Rx", font=small, fill=(60, 60, 60))
    d.line((60, 135, W - 60, 135), fill=(120, 120, 150), width=3)
    ink = (28, 30, 105)
    y = 170
    body = [f"Name: {spec['patient']}      Date: {spec['adm']}", f"Dx: {c['dx']}", "Rx"] + \
           [f"{i}) {n} {dose} {freq}" for i, (n, dose, freq) in enumerate(c["meds"], 1)] + ["", f"- {_doctor(spec)}"]
    for line in body:
        layer = Image.new("RGBA", (W, 90), (0, 0, 0, 0))
        ImageDraw.Draw(layer).text((70 + rng.randint(-6, 6), 10), line, font=hand, fill=ink + (255,))
        layer = layer.rotate(rng.uniform(-1.2, 1.2), resample=Image.BICUBIC)
        img.paste(layer, (0, y + rng.randint(-4, 4)), layer)
        y += 88
    img = img.rotate(1.6, expand=True, fillcolor=(238, 232, 216), resample=Image.BICUBIC)
    noise = Image.effect_noise(img.size, 22).convert("RGB")
    img = Image.blend(img, noise, 0.10).filter(ImageFilter.GaussianBlur(0.7))
    img.save(path, "JPEG", quality=62)


def write_lab_pdf(path, spec, c):
    rows = [["Test", "Result", "Unit", "Reference range", "Flag"]] + [list(t) for t in c["tests"]]
    t = Table(rows, colWidths=[48 * mm, 52 * mm, 24 * mm, 32 * mm, 20 * mm])
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8.5), ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]))
    story = [gp.P(spec["hospital"] + " - Diagnostics", "Title"), gp.P("LAB REPORT", "Heading2"), Spacer(1, 3 * mm),
             gp.kv_table([["Patient", spec["patient"], "Report date", spec["adm"]],
                          ["Specimen", "Blood / imaging", "Policy No", spec["policy"]]]), Spacer(1, 4 * mm), t,
             Spacer(1, 4 * mm), gp.P("Impression", "Heading3"), gp.P(c["impression"])]
    gp.render(path, story)


def write_policy_pdf(path, spec, insurer, sum_insured):
    story = [gp.P(insurer, "Title"), gp.P("POLICY SCHEDULE / CERTIFICATE OF INSURANCE", "Heading2"), Spacer(1, 3 * mm),
             gp.kv_table([["Policy No", spec["policy"], "Insured", spec["patient"]],
                          ["Plan", "Assura Shield Gold", "Insurer", insurer],
                          ["Period from", gp.PERIOD[0], "Period to", gp.PERIOD[1]],
                          ["Sum insured", f"Rs. {gp.fmt(sum_insured)}", "Plan type", "Individual floater"]]),
             Spacer(1, 6 * mm), gp.P("This schedule is issued subject to the terms of the policy wording.")]
    gp.render(path, story)


# ----------------------------------------------------------------- packet builders
def provider_of(policy_no):
    pols = json.loads((gp.APP / "data" / "policies.json").read_text(encoding="utf-8"))["policies"]
    pid = next(p["provider"] for p in pols if p["policy_no"] == policy_no)
    return next(p for p in gp.PROVIDERS if p["id"] == pid)


def med_truth(c):
    return [dict(name=n, dose=d, frequency=f) for n, d, f in c["meds"]]


def add_clinical_docs(folder, truth, spec, kind, rx="pdf", lab=True, policy=None):
    """Write supporting documents next to a packet and record them in its ground truth."""
    c = CLINICAL[kind]
    if rx == "pdf":
        write_prescription_pdf(folder / "prescription.pdf", spec, c)
        truth["files"]["prescription"] = "prescription.pdf"
    elif rx == "jpg":
        write_prescription_jpg(folder / "prescription.jpg", spec, c, seed=int(spec["id"][1:]))
        truth["files"]["prescription"] = "prescription.jpg"
    if rx:
        truth["documents"]["prescription"] = dict(patient_name=spec["patient"], doctor_name=_doctor(spec), date=spec["adm"],
                                                  diagnosis=c["dx"], medications=med_truth(c))
    if lab:
        write_lab_pdf(folder / "lab_report.pdf", spec, c)
        truth["files"]["lab_report"] = "lab_report.pdf"
        truth["documents"]["lab_report"] = dict(patient_name=spec["patient"], report_date=spec["adm"],
                                                lab_name=spec["hospital"] + " - Diagnostics", impression=c["impression"],
                                                tests=[dict(name=t[0], value=t[1], unit=t[2], flag=t[4]) for t in c["tests"]])
    if policy is not None:
        prov = provider_of(spec["policy"])
        write_policy_pdf(folder / "policy_schedule.pdf", spec, prov["name"], policy)
        truth["files"]["policy"] = "policy_schedule.pdf"
        truth["documents"]["policy"] = dict(policy_no=spec["policy"], holder_name=spec["patient"], plan="Assura Shield Gold",
                                            insurer=prov["name"], period_start=gp.PERIOD[0], period_end=gp.PERIOD[1],
                                            sum_insured=policy)


def save(folder, truth):
    (folder / "ground_truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")


def build_discharge(spec, kind, **docs):
    truth = gp.build_packet(spec)
    folder = OUT / truth["folder"]
    add_clinical_docs(folder, truth, spec, kind, **docs)
    save(folder, truth)
    return truth


def build_preauth(spec, kind, required=("preauth_form", "id_proof"), want=None):
    """A pre-authorization packet: no bill or discharge summary exist yet. Expected outcome is supplied in `want`."""
    truth = gp.build_packet(spec)
    folder = OUT / truth["folder"]
    est = truth["documents"]["preauth_form"]["estimated_cost"] if "preauth_form" in truth["documents"] else None
    add_clinical_docs(folder, truth, spec, kind, rx="pdf", lab=True)
    # not a discharge claim: drop discharge-only truth, record the pre-auth specifics
    truth["claim_type"] = "preauth"
    c = truth["claim"]
    for k in ("bill_total", "room_type", "room_rent_per_day", "discharge_date", "los_justification"):
        c.pop(k, None)
    c["estimated_cost"] = est
    missing = [d for d in required if d not in truth["files"]]
    e = truth["expected"]
    e["missing_docs"] = missing
    e["expected_state"] = "INCOMPLETE" if missing else "REVIEWER_QUEUE"
    e["money"] = want.get("money") if want else None
    e["duplicate_lines"] = []
    save(folder, truth)
    return truth


def main():
    only = set(sys.argv[1:])    # optional: rebuild just these packet ids (others, including their cached LLM answers, are left alone)
    OUT.mkdir(parents=True, exist_ok=True)
    gp.PROCS["appendectomy_nofindings"] = dict(
        copy.deepcopy(gp.PROCS["appendectomy"]),
        course=("Patient was admitted and underwent laparoscopic appendectomy under general anaesthesia on the day of "
                "admission."))

    S = gp.S
    new = [
        S("p17", "no_clinical_justification", "Appendectomy; clinical notes show no symptoms or investigations",
          "Neha Kapoor", "1993-05-10", "F", "ASR-HLT-24-0117", gp.H2, "appendectomy_nofindings", "2026-11-05", 3,
          "semi-private", 4000, inception="2024-04-01", rec="QUERY", reviewer=True, flags=["MEDICAL_NECESSITY"]),
        S("p18", "multi_format_complete", "Complete packet: handwritten prescription, lab report, policy schedule",
          "Rahul Verma", "1989-09-23", "M", "ASR-HLT-23-0118", gp.H1, "appendectomy", "2026-11-08", 3,
          "semi-private", 4000, inception="2023-04-01", rec="APPROVE", reviewer=False),
        S("p19", "drug_not_prescribed", "Bill contains a drug that is not on the prescription",
          "Sana Qureshi", "1991-12-02", "F", "ASR-HLT-22-0119", gp.H3, "appendectomy", "2026-11-10", 3,
          "semi-private", 4000, rec="APPROVE", reviewer=True, flags=["BILLING"]),
        S("p20", "policy_doc_mismatch", "Policy schedule shows a different sum insured than the insurer's record",
          "Imran Ali", "1987-06-30", "M", "ASR-HLT-23-0120", gp.H2, "appendectomy", "2026-11-12", 3,
          "semi-private", 4000, inception="2023-04-01", rec="QUERY", reviewer=True, flags=["MISMATCH"]),
        # Anita Deshmukh's SECOND policy, issued by Jeevan Care (her first, ASR-HLT-24-0101, is with Arogya Shield).
        # One claim that is good to go (Sunrise) and one that lights up red (Lotus) for walking through the workflow.
        S("p21", "anita_jeevan_clean", "Anita's Jeevan Care policy: clean appendectomy at Sunrise, everything checks out",
          "Anita Deshmukh", "1988-07-14", "F", "ASR-HLT-24-0126", gp.H1, "appendectomy", "2026-11-13", 3,
          "semi-private", 4000, inception="2024-10-01", provider="jeevan", rec="APPROVE", reviewer=False),
        S("p22", "anita_jeevan_red_flags", "Anita's Jeevan Care policy: 7-night stay, duplicate and inflated billing at Lotus",
          "Anita Deshmukh", "1988-07-14", "F", "ASR-HLT-24-0126", gp.H2, "cholecystectomy", "2026-11-16", 7,
          "semi-private", 4000, inception="2024-10-01", provider="jeevan", recovery=gp.RECOVERY_NO_JUST,
          dup=["CBC"], inflate={"Ceftriaxone": 1250, "Pantoprazole": 900, "Normal Saline": 480},
          rec="QUERY", reviewer=True, flags=["LOS", "DUPLICATE", "BILLING"]),
    ]
    pre = [
        S("q01", "preauth_clean", "Pre-authorization, clean appendectomy, in network",
          "Divya Menon", "1994-02-18", "F", "ASR-HLT-24-0121", gp.H1, "appendectomy", "2026-12-02", 3, "semi-private", 4000,
          inception="2024-04-01", docs=["preauth_form", "id_proof"], rec="APPROVE", reviewer=False),
        S("q02", "preauth_missing_id", "Pre-authorization without the patient ID -> incomplete",
          "Karan Malhotra", "1985-10-12", "M", "ASR-HLT-22-0122", gp.H2, "appendectomy", "2026-12-03", 3, "semi-private", 4000,
          docs=["preauth_form"], rec="QUERY", reviewer=True, flags=["MISSING_DOC"]),
        S("q03", "preauth_waiting_period", "Pre-authorization for cataract inside the 24-month waiting period",
          "Pallavi Rao", "1972-08-21", "F", "ASR-HLT-25-0123", gp.H3, "cataract", "2026-12-04", 1, "semi-private", 3000,
          inception="2025-09-01", docs=["preauth_form", "id_proof"], rec="REJECT", reviewer=True, failed=["R04_SPECIFIC_WAIT"]),
        S("q04", "preauth_out_of_network", "Pre-authorization at a non-network hospital -> reimbursement",
          "Gopal Nair", "1981-01-09", "M", "ASR-HLT-23-0124", gp.H4, "appendectomy", "2026-12-05", 3, "semi-private", 4000,
          inception="2023-04-01", docs=["preauth_form", "id_proof"], rec="REIMBURSEMENT", reviewer=True, failed=["R09_NETWORK"]),
        S("q05", "preauth_senior_copay", "Pre-authorization for a 66-year-old: 10% co-pay reduces the cashless limit",
          "Meenakshi Iyer", "1960-04-04", "F", "ASR-HLT-21-0125", gp.H2, "cataract", "2026-12-06", 1, "semi-private", 3000,
          inception="2021-04-01", docs=["preauth_form", "id_proof"], rec="APPROVE", reviewer=False),
    ]

    # master data: policies for the new patients are appended (existing 15 keep their order and provider)
    # order matters: providers alternate by position, so policies added later must go LAST to keep earlier ones unchanged
    for s in new[:4] + pre + new[4:]:
        if s["id"] not in {x["id"] for x in gp.SPECS}:
            gp.SPECS.append(s)
    gp.write_master_data()

    # p19: one extra pharmacy line that is not on the prescription
    original = gp.build_lines

    def with_extra(spec):
        lines = original(spec)
        if spec["id"] == "p19":
            adm = date.fromisoformat(spec["adm"])
            amt = 3 * 950
            lines.insert(len(lines) - 2, dict(description="Inj. Meropenem 1g", category="pharmacy",
                                              date=(adm + timedelta(days=1)).isoformat(), qty=3, unit_price=950, amount=amt))
        return lines
    gp.build_lines = with_extra

    def limit(est, spec):
        cp = gp.half_up(est * 0.10) if gp.age_at(spec["dob"], spec["adm"]) >= 60 else 0
        return dict(claimed=est, payable=est - cp, patient_owes=cp)

    jobs = [   # (spec, builder); `only` limits which are (re)built so cached LLM answers for the others stay valid
        (new[0], lambda s: build_discharge(s, "appendectomy", rx=None, lab=False)),
        (new[1], lambda s: build_discharge(s, "appendectomy", rx="jpg", lab=True, policy=gp.SI)),
        (new[2], lambda s: build_discharge(s, "appendectomy", rx="pdf", lab=False)),
        (new[3], lambda s: build_discharge(s, "appendectomy", rx="pdf", lab=False, policy=300_000)),
        (new[4], lambda s: build_discharge(s, "appendectomy", rx="pdf", lab=True, policy=gp.SI)),   # p21: the full set
        (new[5], lambda s: build_discharge(s, "appendectomy", rx=None, lab=False)),   # p22: no supporting documents; `kind` only picks clinical text for extra docs
    ]
    for s in pre:
        def make(s=s):
            est = int(round(sum(l["amount"] for l in gp.build_lines(s)) * 0.95, -3))
            kind = "cataract" if s["proc"] == "cataract" else "appendectomy"
            return build_preauth(s, kind, want=dict(money=limit(est, s) if s["rec"] == "APPROVE" else None))
        jobs.append((s, lambda _s, make=make: make()))
    built = [build(s) for s, build in jobs if not only or s["id"] in only]
    # manifest: append the new packets (the first 16 stay as generated)
    mpath = OUT / "manifest.json"
    manifest = [m for m in json.loads(mpath.read_text(encoding="utf-8")) if m["packet_id"] not in {b["packet_id"] for b in built}]
    for b in built:
        manifest.append(dict(packet_id=b["packet_id"], folder=b["folder"], scenario=b["scenario"],
                             recommendation=b["expected"]["recommendation"], claim_type=b["claim_type"]))
    mpath.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for b in built:
        print(b["packet_id"], b["claim_type"], sorted(b["files"]), "->", b["expected"]["recommendation"])


if __name__ == "__main__":
    main()
