"""Generate 16 synthetic claim packets (PDF/JPG) + ground_truth.json each.

Run from repo root:  backend/.venv/Scripts/python scripts/generate_packets.py
Also writes backend/app/data/policies.json and hospitals.json (policy master data).
Everything is fictional. Deterministic (seeded), so reruns give identical output.
"""
import json
import random
import shutil
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

import yaml
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "packets"
APP = ROOT / "backend" / "app"
RULES = yaml.safe_load((APP / "policy" / "rules.yaml").read_text(encoding="utf-8"))
RULE = {r["id"]: r for r in RULES["rules"]}

SI = 500_000
PERIOD = ("2026-04-01", "2027-03-31")
ALL_DOCS = ["bill", "discharge_summary", "preauth_form", "id_proof"]

H1 = "Sunrise Multispeciality Hospital, Pune"
H2 = "Lotus Care Hospital, Bengaluru"
H3 = "MedPlus City Hospital, Hyderabad"
H4 = "Green Valley Nursing Home, Nashik"
HOSPITALS = {
    H1: ("12 MG Road, Pune 411001", True),
    H2: ("45 Residency Road, Bengaluru 560025", True),
    H3: ("8 Banjara Hills, Hyderabad 500034", True),
    H4: ("3 College Road, Nashik 422005", False),
}

# ----------------------------------------------------------------- procedure templates
# pharmacy: (description, qty, unit_price, day_offset); labs: (description, price)
PROCS = {
    "appendectomy": dict(
        dx="Acute appendicitis", proc="Laparoscopic appendectomy",
        nursing=700, visit=0, surgeon=28000, anaes=9000, ot=14000, procedure=20000, implant=None,
        pharmacy=[("Inj. Ceftriaxone 1g", 6, 110, 1), ("Inj. Pantoprazole 40mg", 4, 110, 1),
                  ("IV Normal Saline 500ml", 8, 90, 0), ("Inj. Ondansetron 4mg", 4, 40, 1),
                  ("Inj. Tramadol 50mg", 3, 50, 1)],
        labs=[("CBC (Complete Blood Count)", 450), ("CRP (C-Reactive Protein)", 600), ("USG Abdomen", 1200)],
        course=("Patient presented with right iliac fossa pain, fever and vomiting for 2 days. Ultrasound and "
                "blood work were consistent with acute appendicitis. Underwent laparoscopic appendectomy under "
                "general anaesthesia on the day of admission.")),
    "cataract": dict(
        dx="Senile cataract, right eye", proc="Phacoemulsification with foldable IOL implantation",
        nursing=400, visit=0, surgeon=9000, anaes=2000, ot=4500, procedure=0,
        implant=("Intraocular lens (foldable)", 12000),
        pharmacy=[("Eye drops - Moxifloxacin 0.5%", 2, 180, 0), ("Eye drops - Prednisolone 1%", 1, 140, 0)],
        labs=[("Pre-op ECG", 350), ("Blood glucose (RBS)", 60)],
        course=("Patient presented with gradual painless diminution of vision in the right eye. Underwent "
                "uneventful phacoemulsification with foldable IOL implantation under topical anaesthesia.")),
    "dka": dict(
        dx="Diabetic ketoacidosis in Type 2 diabetes mellitus", proc="Medical management (IV fluids, insulin infusion)",
        nursing=700, visit=1500, surgeon=0, anaes=0, ot=0, procedure=0, implant=None,
        pharmacy=[("Inj. Insulin Regular", 10, 250, 0), ("IV Normal Saline 500ml", 20, 90, 0),
                  ("Inj. Pantoprazole 40mg", 5, 110, 1), ("Inj. Ceftriaxone 1g", 6, 110, 1)],
        labs=[("ABG (Arterial Blood Gas) x3", 2700), ("HbA1c", 550), ("Blood glucose monitoring (RBS) x12", 600),
              ("CBC (Complete Blood Count)", 450)],
        course=("Presented with vomiting, abdominal pain and drowsiness; blood glucose 540 mg/dL, ketonuria, "
                "arterial pH 7.12. Known Type 2 diabetes mellitus for 9 years on oral agents. Managed with IV "
                "fluids and insulin infusion with resolution of acidosis.")),
    "rhinoplasty": dict(
        dx="Deviated nasal profile - aesthetic correction", proc="Rhinoplasty (cosmetic)",
        nursing=700, visit=0, surgeon=60000, anaes=10000, ot=15000, procedure=0, implant=None,
        pharmacy=[("Inj. Ceftriaxone 1g", 3, 110, 0), ("Inj. Ondansetron 4mg", 2, 40, 0)],
        labs=[("CBC (Complete Blood Count)", 450)],
        course=("Patient desired aesthetic improvement of the nasal profile. Underwent elective rhinoplasty "
                "under general anaesthesia.")),
    "cholecystectomy": dict(
        dx="Symptomatic cholelithiasis (gallstones)", proc="Laparoscopic cholecystectomy",
        nursing=700, visit=0, surgeon=32000, anaes=9000, ot=14000, procedure=18000, implant=None,
        pharmacy=[("Inj. Ceftriaxone 1g", 6, 110, 1), ("Inj. Pantoprazole 40mg", 4, 110, 1),
                  ("IV Normal Saline 500ml", 8, 90, 0), ("Inj. Tramadol 50mg", 3, 50, 1)],
        labs=[("CBC (Complete Blood Count)", 450), ("USG Abdomen", 1200)],
        course=("Presented with recurrent right upper abdominal pain; ultrasound showed multiple gallstones. "
                "Underwent elective laparoscopic cholecystectomy under general anaesthesia.")),
}

RECOVERY_OK = "Post-operative recovery was uneventful. Discharged in stable condition."
RECOVERY_NO_JUST = "Patient remained admitted for observation and supportive care. Discharged in stable condition."
RECOVERY_PARTIAL = ("Patient developed low-grade fever on post-operative day 2 and was observed with symptomatic "
                    "treatment. Discharged once afebrile.")

# ----------------------------------------------------------------- packet specs
def S(id, slug, scenario, patient, dob, gender, policy, hospital, proc, adm, nights, room, rate, **kw):
    spec = dict(id=id, slug=slug, scenario=scenario, patient=patient, dob=dob, gender=gender, policy=policy,
                hospital=hospital, proc=proc, adm=adm, nights=nights, room=room, rate=rate,
                inception="2022-04-01", ped=[], docs=list(ALL_DOCS), recovery=RECOVERY_OK, los_text=None,
                dup=[], inflate={}, bill_name=None, bill_age=None, scanned=False, submitted=None,
                rec="APPROVE", reviewer=False, failed=[], review=[], flags=[], payable=True,
                ambiguous=False, low_conf=False, duplicate_of=None, brand_policy=None)
    spec.update(kw)
    return spec


SPECS = [
    S("p01", "clean_appendectomy", "Clean laparoscopic appendectomy, in-network, all docs",
      "Anita Deshmukh", "1988-07-14", "F", "ASR-HLT-24-0101", H1, "appendectomy", "2026-10-05", 3,
      "semi-private", 4000, inception="2023-04-01"),
    S("p02", "clean_cataract", "Clean cataract within sub-limit; age 67 so 10% co-pay applies",
      "Suresh Iyer", "1959-02-09", "M", "ASR-HLT-21-0102", H2, "cataract", "2026-10-20", 1,
      "semi-private", 3000, inception="2021-04-01"),
    S("p03", "missing_discharge_summary", "Missing discharge summary -> query hospital",
      "Meera Nair", "1991-11-02", "F", "ASR-HLT-23-0103", H3, "appendectomy", "2026-11-18", 3,
      "semi-private", 4000, inception="2023-04-01", docs=["bill", "preauth_form", "id_proof"],
      submitted="2026-11-25", rec="QUERY", reviewer=True, flags=["MISSING_DOC"], payable=False),
    S("p04", "missing_preauth_and_id", "Missing pre-auth form and ID proof -> incomplete",
      "Vikram Rao", "1985-05-21", "M", "ASR-HLT-23-0104", H1, "appendectomy", "2026-11-10", 3,
      "general", 2500, inception="2023-04-01", docs=["bill", "discharge_summary"],
      submitted="2026-11-24", rec="QUERY", reviewer=True, flags=["MISSING_DOC"], payable=False),
    S("p05", "cataract_waiting_period", "Cataract within 24-month specific waiting period -> reject (3.3)",
      "Kavita Joshi", "1974-09-30", "F", "ASR-HLT-25-0105", H1, "cataract", "2026-10-14", 1,
      "semi-private", 3000, inception="2025-06-01",
      rec="REJECT", reviewer=True, failed=["R04_SPECIFIC_WAIT"], payable=False),
    S("p06", "ped_diabetes_complication", "Diabetic ketoacidosis inside 36-month PED window -> review, likely reject",
      "Imran Sheikh", "1979-01-17", "M", "ASR-HLT-25-0106", H3, "dka", "2026-09-02", 5,
      "semi-private", 4000, inception="2025-02-10", ped=["Type 2 Diabetes Mellitus"],
      rec="REJECT", reviewer=True, review=["R03_PED_WAIT"], payable=False),
    S("p07", "room_rent_over_cap", "Private room Rs.8000/day vs cap Rs.5000/day -> proportionate deduction",
      "Rohan Mehta", "1990-03-08", "M", "ASR-HLT-22-0107", H2, "appendectomy", "2026-10-12", 3,
      "private", 8000, rec="PARTIAL", reviewer=True, failed=["R06_ROOM_RENT", "R07_PROPORTIONATE"]),
    S("p08", "cosmetic_exclusion", "Cosmetic rhinoplasty -> excluded (4.1)",
      "Sneha Kulkarni", "1996-06-25", "F", "ASR-HLT-24-0108", H1, "rhinoplasty", "2026-09-18", 1,
      "semi-private", 4000, inception="2024-04-01",
      rec="REJECT", reviewer=True, failed=["R05_EXCLUSION"], payable=False),
    S("p09", "out_of_network", "Out-of-network hospital -> route to reimbursement (6.1)",
      "Arjun Reddy", "1983-12-04", "M", "ASR-HLT-23-0109", H4, "appendectomy", "2026-10-27", 3,
      "semi-private", 4000, inception="2023-04-01",
      rec="REIMBURSEMENT", reviewer=True, failed=["R09_NETWORK"], payable=False),
    S("p10", "duplicate_line_items", "Duplicate CBC and Pantoprazole lines on the bill",
      "Pooja Singh", "1987-08-19", "F", "ASR-HLT-22-0110", H2, "appendectomy", "2026-11-03", 3,
      "semi-private", 4000, dup=["CBC", "Pantoprazole"], rec="PARTIAL", reviewer=True, flags=["DUPLICATE"]),
    S("p11", "inflated_pharmacy", "Pharmacy items billed far above benchmark",
      "Manoj Gupta", "1981-04-02", "M", "ASR-HLT-23-0111", H3, "appendectomy", "2026-10-22", 3,
      "semi-private", 4000, inflate={"Ceftriaxone": 1250, "Pantoprazole": 900, "Normal Saline": 480},
      rec="APPROVE", reviewer=True, flags=["BILLING"]),
    S("p12", "name_age_mismatch", "Patient name and age differ between bill and discharge summary",
      "Rajesh Kumar Sharma", "1984-03-12", "M", "ASR-HLT-22-0112", H1, "appendectomy", "2026-11-06", 3,
      "semi-private", 4000, bill_name="Rakesh Kumar Sharma", bill_age=39,
      rec="QUERY", reviewer=True, flags=["MISMATCH"]),
    S("p13", "los_extended_no_justification", "7-night stay for laparoscopic cholecystectomy (max 3), no justification",
      "Lakshmi Venkatesh", "1976-10-11", "F", "ASR-HLT-21-0113", H2, "cholecystectomy", "2026-10-08", 7,
      "semi-private", 4000, inception="2021-04-01", recovery=RECOVERY_NO_JUST,
      rec="QUERY", reviewer=True, flags=["LOS"]),
    S("p14", "duplicate_claim", "Second submission for the same admission as p01",
      "Anita Deshmukh", "1988-07-14", "F", "ASR-HLT-24-0101", H1, "appendectomy", "2026-10-05", 3,
      "semi-private", 4000, inception="2023-04-01", submitted="2026-10-12", duplicate_of="p01",
      rec="REJECT", reviewer=True, flags=["DUPLICATE"], payable=False),
    S("p15", "scanned_low_quality_bill", "Scanned, rotated, noisy bill image -> low confidence -> reviewer",
      "Deepak Verma", "1992-02-14", "M", "ASR-HLT-23-0115", H3, "appendectomy", "2026-11-12", 3,
      "semi-private", 4000, inception="2023-04-01", scanned=True, rec="APPROVE", reviewer=True, low_conf=True, flags=["UNCLEAR"]),
    S("p16", "los_ambiguous_justification", "5-night appendectomy (max 4) with vague partial justification",
      "Farah Khan", "1986-09-09", "F", "ASR-HLT-22-0116", H1, "appendectomy", "2026-11-14", 5,
      "semi-private", 4000, recovery=RECOVERY_PARTIAL, los_text=RECOVERY_PARTIAL, ambiguous=True,
      rec="APPROVE", reviewer=True, flags=["LOS"]),
]

# ----------------------------------------------------------------- helpers
def age_at(dob: str, on: str) -> int:
    d, o = date.fromisoformat(dob), date.fromisoformat(on)
    return o.year - d.year - ((o.month, o.day) < (d.month, d.day))


def half_up(x: float) -> int:
    return int(x + 0.5)


def fmt(x) -> str:
    return f"{x:,.0f}"


def is_nonpayable(desc: str) -> bool:
    d = desc.lower()
    return any(k in d for k in RULES["non_payables"])


def build_lines(spec: dict) -> list[dict]:
    t = PROCS[spec["proc"]]
    adm = date.fromisoformat(spec["adm"])
    n = spec["nights"]
    lines: list[dict] = []

    def add(desc, cat, dt, qty, rate):
        lines.append(dict(description=desc, category=cat, date=dt.isoformat(), qty=qty,
                          unit_price=rate, amount=half_up(qty * rate)))

    add(f"Room rent - {spec['room']}", "room", adm, n, spec["rate"])
    add("Nursing charges", "nursing", adm, n, t["nursing"])
    if t["visit"]:
        add("Consultant physician visit charges", "doctor_fee", adm, n, t["visit"])
    if t["surgeon"]:
        add(f"Surgeon fee - {t['proc']}", "doctor_fee", adm, 1, t["surgeon"])
    if t["anaes"]:
        add("Anaesthesia charges", "doctor_fee", adm, 1, t["anaes"])
    if t["ot"]:
        add("Operation theatre charges", "procedure", adm, 1, t["ot"])
    if t["procedure"]:
        add(f"Procedure charges - {t['proc']}", "procedure", adm, 1, t["procedure"])
    if t["implant"]:
        add(t["implant"][0], "implant", adm, 1, t["implant"][1])
    for desc, qty, rate, off in t["pharmacy"]:
        for key, new_rate in spec["inflate"].items():
            if key.lower() in desc.lower():
                rate = new_rate
        add(desc, "pharmacy", adm + timedelta(days=min(off, n)), qty, rate)
    for desc, price in t["labs"]:
        add(desc, "lab", adm, 1, price)
    add("Registration & admission charges", "admin", adm, 1, 500 if spec["proc"] != "cataract" else 300)
    if spec["proc"] != "cataract":
        add("Surgical gloves & face masks", "consumable", adm, 1, 650)

    for key in spec["dup"]:  # duplicate the matching line right after the original
        for i, l in enumerate(lines):
            if key.lower() in l["description"].lower():
                lines.insert(i + 1, dict(l))
                break
    return lines


def oracle(spec: dict, lines: list[dict]) -> dict:
    """Independent expected-payable calculation. Mirrors rules.yaml amount_order."""
    claimed = sum(l["amount"] for l in lines)
    disallowed, kept, seen = [], [], set()
    for l in lines:
        key = (l["description"].lower(), l["date"], l["qty"], l["unit_price"])
        if key in seen:
            disallowed.append(dict(item=l["description"], amount=l["amount"], clause_id="8.2", reason="duplicate"))
            continue
        seen.add(key)
        if is_nonpayable(l["description"]):
            disallowed.append(dict(item=l["description"], amount=l["amount"], clause_id="8.1", reason="non-payable"))
            continue
        kept.append(l)
    total = sum(l["amount"] for l in kept)

    cap = SI * RULE["R06_ROOM_RENT"]["room_pct_of_si"] / 100
    room = next((l for l in kept if l["category"] == "room"), None)
    if room and room["unit_price"] > cap:
        ratio = cap / room["unit_price"]
        room_ded = half_up((room["unit_price"] - cap) * room["qty"])
        disallowed.append(dict(item="Room rent above cap", amount=room_ded, clause_id="5.1", reason="room rent cap"))
        total -= room_ded
        for l in kept:
            if l["category"] in RULE["R07_PROPORTIONATE"]["applies_to_categories"]:
                ded = half_up(l["amount"] * (1 - ratio))
                disallowed.append(dict(item=l["description"], amount=ded, clause_id="5.2",
                                       reason="proportionate deduction"))
                total -= ded

    for name, lim in RULE["R08_SUBLIMIT"]["limits"].items():
        if name in spec["proc"] or (name == "cataract" and spec["proc"] == "cataract"):
            if total > lim:
                disallowed.append(dict(item=f"{name} sub-limit", amount=total - lim, clause_id="5.3", reason="sub-limit"))
                total = lim

    age = age_at(spec["dob"], spec["adm"])
    if age >= RULE["R10_COPAY"]["age_at_least"]:
        cp = half_up(total * RULE["R10_COPAY"]["percent"] / 100)
        disallowed.append(dict(item="Co-payment", amount=cp, clause_id="7.1", reason="co-pay"))
        total -= cp
    payable = max(0, total)
    return dict(claimed=claimed, disallowed=disallowed, payable=payable, patient_owes=claimed - payable)


# ----------------------------------------------------------------- PDF rendering
ST = getSampleStyleSheet()


def P(text, style="BodyText"):
    return Paragraph(escape(str(text)), ST[style])


def footer(canvas, doc):
    canvas.setFont("Helvetica", 7)
    canvas.drawString(15 * mm, 8 * mm, "SYNTHETIC DATA - for demonstration only. Not a real document.")


def render(path: Path, story: list) -> None:
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                      topMargin=15 * mm, bottomMargin=15 * mm).build(story, onFirstPage=footer, onLaterPages=footer)


def kv_table(rows):
    t = Table(rows, colWidths=[28 * mm, 62 * mm, 28 * mm, 62 * mm])
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 9), ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                           ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def write_bill(path: Path, spec, lines, bill_no, name, age, total):
    addr = HOSPITALS[spec["hospital"]][0]
    dis = (date.fromisoformat(spec["adm"]) + timedelta(days=spec["nights"])).isoformat()
    story = [P(spec["hospital"], "Title"), P(addr), P("FINAL HOSPITAL BILL", "Heading2"), Spacer(1, 3 * mm),
             kv_table([["Bill No", bill_no, "Bill Date", dis],
                       ["Patient", name, "Age / Sex", f"{age} / {spec['gender']}"],
                       ["Policy No", spec["policy"], "Admission", spec["adm"]],
                       ["Room type", spec["room"], "Discharge", dis]]),
             Spacer(1, 4 * mm)]
    data = [["Date", "Description", "Qty", "Rate (Rs.)", "Amount (Rs.)"]]
    data += [[l["date"], l["description"], fmt(l["qty"]), fmt(l["unit_price"]), fmt(l["amount"])] for l in lines]
    data.append(["", "", "", "Total Bill Amount", fmt(total)])
    t = Table(data, colWidths=[24 * mm, 82 * mm, 14 * mm, 26 * mm, 34 * mm], repeatRows=1)
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8.5), ("GRID", (0, 0), (-1, -2), 0.3, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey), ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                           ("FONTNAME", (3, -1), (-1, -1), "Helvetica-Bold"), ("LINEABOVE", (3, -1), (-1, -1), 0.8, colors.black)]))
    story += [t, Spacer(1, 6 * mm), P("Authorised signatory: ______________   (Billing Dept.)")]
    render(path, story)


def write_summary(path: Path, spec, t, dis, age):
    story = [P(spec["hospital"], "Title"), P("DISCHARGE SUMMARY", "Heading2"), Spacer(1, 3 * mm),
             kv_table([["Patient", spec["patient"], "DOB / Age", f"{spec['dob']} / {age}"],
                       ["Policy No", spec["policy"], "Sex", spec["gender"]],
                       ["Admission", spec["adm"], "Discharge", dis],
                       ["Length of stay", f"{spec['nights']} night(s)", "Treating Dr.", "Dr. A. Kapoor"]]),
             Spacer(1, 4 * mm),
             P("Diagnosis", "Heading3"), P(t["dx"]),
             P("Procedure / Treatment", "Heading3"), P(t["proc"]),
             P("Hospital course", "Heading3"), P(t["course"] + " " + spec["recovery"]),
             P("Discharge advice", "Heading3"), P("Review in 7 days. Continue prescribed medication. Avoid strenuous activity."),
             Spacer(1, 6 * mm), P("Signature: Dr. A. Kapoor, Consultant")]
    render(path, story)


def write_preauth(path: Path, spec, t, est):
    story = [P(spec["hospital"], "Title"), P("CASHLESS PRE-AUTHORISATION REQUEST FORM", "Heading2"), Spacer(1, 3 * mm),
             kv_table([["Patient", spec["patient"], "DOB", spec["dob"]],
                       ["Policy No", spec["policy"], "Sex", spec["gender"]],
                       ["Hospital", spec["hospital"], "Planned admission", spec["adm"]],
                       ["Diagnosis", t["dx"], "Planned procedure", t["proc"]],
                       ["Estimated cost", f"Rs. {fmt(est)}", "Room type", spec["room"]]]),
             Spacer(1, 8 * mm), P("Patient signature: ______________      Doctor signature: ______________")]
    render(path, story)


def write_id(path: Path, spec, idno):
    story = [P("GOVERNMENT PHOTO ID (SYNTHETIC SAMPLE)", "Title"), Spacer(1, 5 * mm),
             kv_table([["Name", spec["patient"], "ID No", idno],
                       ["Date of birth", spec["dob"], "Sex", spec["gender"]]]),
             Spacer(1, 6 * mm), P("[ photo placeholder ]")]
    render(path, story)


def degrade_to_scan(pdf_path: Path, jpg_path: Path, seed: int) -> None:
    """Rasterise, rotate, tint, add noise and blur, save as low-quality JPEG."""
    import fitz
    from PIL import Image, ImageFilter

    rng = random.Random(seed)
    pix = fitz.open(str(pdf_path))[0].get_pixmap(matrix=fitz.Matrix(1.4, 1.4))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    img = img.rotate(2.8, expand=True, fillcolor=(236, 230, 214), resample=Image.BICUBIC)
    noise = Image.effect_noise(img.size, 38).convert("RGB")
    img = Image.blend(img, noise, 0.22)
    img = img.filter(ImageFilter.GaussianBlur(1.1))
    tint = Image.new("RGB", img.size, (245, 232, 190))
    img = Image.blend(img, tint, 0.18)
    img.save(jpg_path, "JPEG", quality=38)


# ----------------------------------------------------------------- main
def build_packet(spec: dict) -> dict:
    rng = random.Random(int(spec["id"][1:]))
    t = PROCS[spec["proc"]]
    adm = date.fromisoformat(spec["adm"])
    dis = (adm + timedelta(days=spec["nights"])).isoformat()
    age = age_at(spec["dob"], spec["adm"])
    lines = build_lines(spec)
    total = sum(l["amount"] for l in lines)
    est = int(round(total * 0.95, -3))
    bill_no = f"BL/2026/{rng.randint(10000, 99999)}"
    idno = f"SYN-{rng.randint(1000, 9999)}-{rng.randint(1000, 9999)}"
    bill_name = spec["bill_name"] or spec["patient"]
    bill_age = spec["bill_age"] or age

    folder = OUT / f"{spec['id']}_{spec['slug']}"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)

    files = {}
    if "bill" in spec["docs"]:
        bill_pdf = folder / "bill.pdf"
        write_bill(bill_pdf, spec, lines, bill_no, bill_name, bill_age, total)
        files["bill"] = "bill.pdf"
        if spec["scanned"]:
            degrade_to_scan(bill_pdf, folder / "bill_scan.jpg", seed=15)
            bill_pdf.unlink()
            files["bill"] = "bill_scan.jpg"
    if "discharge_summary" in spec["docs"]:
        write_summary(folder / "discharge_summary.pdf", spec, t, dis, age)
        files["discharge_summary"] = "discharge_summary.pdf"
    if "preauth_form" in spec["docs"]:
        write_preauth(folder / "preauth_form.pdf", spec, t, est)
        files["preauth_form"] = "preauth_form.pdf"
    if "id_proof" in spec["docs"]:
        write_id(folder / "id_proof.pdf", spec, idno)
        files["id_proof"] = "id_proof.pdf"

    common = dict(policy_no=spec["policy"], hospital=spec["hospital"], admission_date=spec["adm"],
                  discharge_date=dis)
    documents = {}
    if "bill" in files:
        documents["bill"] = dict(common, bill_no=bill_no, patient_name=bill_name, patient_age=bill_age,
                                 room_type=spec["room"], room_rent_per_day=spec["rate"], bill_lines=lines,
                                 bill_total=total)
    if "discharge_summary" in files:
        documents["discharge_summary"] = dict(common, patient_name=spec["patient"], patient_dob=spec["dob"],
                                              patient_age=age, diagnosis=t["dx"], procedure=t["proc"],
                                              length_of_stay=spec["nights"], los_justification=spec["los_text"])
    if "preauth_form" in files:
        documents["preauth_form"] = dict(policy_no=spec["policy"], hospital=spec["hospital"], patient_name=spec["patient"],
                                         patient_dob=spec["dob"], diagnosis=t["dx"], procedure=t["proc"],
                                         admission_date=spec["adm"], estimated_cost=est)
    if "id_proof" in files:
        documents["id_proof"] = dict(patient_name=spec["patient"], patient_dob=spec["dob"], id_number=idno)

    claim = dict(common, patient_name=spec["patient"], patient_dob=spec["dob"], patient_age=age,
                 diagnosis=t["dx"], procedure=t["proc"], room_type=spec["room"], room_rent_per_day=spec["rate"],
                 bill_total=total, los_justification=spec["los_text"])
    money = oracle(spec, lines) if spec["payable"] else None
    missing = [d for d in ALL_DOCS if d not in spec["docs"]]
    submitted = spec["submitted"] or (adm + timedelta(days=spec["nights"] + 1)).isoformat()

    truth = dict(
        packet_id=spec["id"], folder=folder.name, scenario=spec["scenario"], claim_type="discharge",
        submitted_on=submitted, files=files, claim=claim, documents=documents,
        expected=dict(
            recommendation=spec["rec"], ambiguous=spec["ambiguous"], needs_reviewer=spec["reviewer"],
            expected_state="INCOMPLETE" if missing else "REVIEWER_QUEUE",
            rules_failed=spec["failed"], rules_review=spec["review"], flag_kinds=spec["flags"],
            missing_docs=missing, expect_low_confidence=spec["low_conf"], duplicate_of=spec["duplicate_of"],
            duplicate_lines=[next(l["description"] for l in lines if k.lower() in l["description"].lower())
                             for k in spec["dup"]],
            money=money,
        ),
    )
    (folder / "ground_truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    return truth


PROVIDERS = [
    dict(id="arogya", name="Arogya Shield Health Insurance", short="Arogya Shield", code="ASH"),
    dict(id="jeevan", name="Jeevan Care Insurance Co.", short="Jeevan Care", code="JCI"),
]


def write_master_data() -> None:
    policies, seen = [], set()
    for s in SPECS:
        if s["policy"] in seen:
            continue
        seen.add(s["policy"])
        policies.append(dict(policy_no=s["policy"], provider=s.get("provider") or PROVIDERS[len(policies) % 2]["id"],
                             holder_name=s["patient"], dob=s["dob"], gender=s["gender"],
                             plan="Assura Shield Gold", inception_date=s["inception"], period_start=PERIOD[0],
                             period_end=PERIOD[1], sum_insured=SI, si_utilized=0, declared_ped=s["ped"]))
    d = APP / "data"
    (d / "providers.json").write_text(json.dumps({"providers": PROVIDERS}, indent=2), encoding="utf-8")
    (d / "policies.json").write_text(json.dumps({"policies": policies}, indent=2), encoding="utf-8")
    hospitals = [dict(name=n, address=a, network=net) for n, (a, net) in HOSPITALS.items()]
    (d / "hospitals.json").write_text(json.dumps({"hospitals": hospitals}, indent=2), encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for spec in SPECS:
        truth = build_packet(spec)
        manifest.append(dict(packet_id=truth["packet_id"], folder=truth["folder"], scenario=truth["scenario"],
                             recommendation=truth["expected"]["recommendation"]))
        print(f"{truth['packet_id']}  {truth['scenario']}")
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    write_master_data()
    print(f"\n{len(SPECS)} packets written to {OUT}")


if __name__ == "__main__":
    main()
