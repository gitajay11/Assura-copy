r"""Synthetic HANDWRITTEN claim documents, to test how well the vision model reads them.

One appendectomy case (patient AJAYKUMAR A, Platinum plan, see CREDENTIALS.md) is written out by hand-style fonts as
three documents: a prescription, an itemised bill and a discharge summary. The same facts are rendered at three
levels, each photographed like a phone snapshot (slight rotation, uneven light, blur, noise, JPEG):

    hw01_neat    clear handwriting, a good photo
    hw02_medium  slanted joined-up writing, shaky baseline, an average photo
    hw03_messy   small hurried writing, crossed-out words, a poor photo

Files go to sample_uploads/; the answer key goes to data/handwritten_truth.json (never uploaded). Real handwriting is
harder than any font, so treat the results as a floor for the pipeline, not a promise about a doctor's scribble.

    backend\.venv\Scripts\python scripts\generate_handwritten_sets.py
"""
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "sample_uploads"
FONTS = Path("C:/Windows/Fonts")
W, H = 1240, 1754                     # A4 at 150 dpi

# ----------------------------------------------------------------------------------------------- the case
PATIENT, DOB, AGE = "AJAYKUMAR A", "1995-03-12", 31
POLICY, HOSPITAL = "ASR-HLT-26-0154", "Sunrise Multispeciality Hospital, Pune"
ADM, DIS, NIGHTS = "2026-11-20", "2026-11-23", 3
DIAG, PROC = "Acute appendicitis", "Laparoscopic appendectomy"
DOCTOR, BILL_NO = "Dr. R. Menon", "SMH/26/48213"
RATE = 6000
LINES = [("Room rent (semi-private) 3 days", 3 * RATE), ("Surgeon fee", 40000), ("Operation theatre charges", 25000),
         ("Pharmacy", 8500), ("Laboratory", 3200), ("Nursing charges", 4500)]
TOTAL = sum(a for _, a in LINES)
MEDS = [("Tab Augmentin 625 mg", "1-0-1 x 5 days"), ("Tab Pantoprazole 40 mg", "1-0-0 before food"),
        ("Tab Paracetamol 650 mg", "SOS for pain")]


def dmy(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


TRUTH = {
    "note": "Answer key for the handwritten sets; identical for hw01..hw03 (only the handwriting differs).",
    "documents": {
        "prescription": {"patient_name": PATIENT, "doctor_name": DOCTOR, "date": DIS, "diagnosis": DIAG,
                         "medications": [{"name": n} for n, _ in MEDS]},
        "bill": {"patient_name": PATIENT, "patient_age": AGE, "policy_no": POLICY, "hospital": HOSPITAL,
                 "bill_no": BILL_NO, "admission_date": ADM, "discharge_date": DIS, "room_type": "semi-private",
                 "room_rent_per_day": RATE, "bill_total": TOTAL,
                 "bill_lines": [{"description": d, "amount": a} for d, a in LINES]},
        "discharge_summary": {"patient_name": PATIENT, "patient_dob": DOB, "policy_no": POLICY, "hospital": HOSPITAL,
                              "diagnosis": DIAG, "procedure": PROC, "admission_date": ADM, "discharge_date": DIS,
                              "length_of_stay": NIGHTS},
    },
}

# ----------------------------------------------------------------------------------------------- the writing
LEVELS = {
    # font file, size, per-letter rotation (deg), baseline wander (px), size variance, ink colour, blur, jpeg quality, tilt
    "hw01_neat":   dict(font="Inkfree.ttf", size=46, rot=2.0, wander=2, var=0.04, ink=(25, 40, 120), blur=0.4, q=88, tilt=0.6, noise=6, strike=False),
    "hw02_medium": dict(font="segoesc.ttf", size=40, rot=5.0, wander=5, var=0.10, ink=(35, 45, 105), blur=0.8, q=72, tilt=1.6, noise=10, strike=False),
    "hw03_messy":  dict(font="FREESCPT.TTF", size=54, rot=6.0, wander=5, var=0.10, ink=(70, 75, 95), blur=1.3, q=52, tilt=3.0, noise=16, strike=True),
}


def paper(rng: random.Random, ruled: bool) -> Image.Image:
    img = Image.new("RGB", (W, H), (250, 247, 238))
    d = ImageDraw.Draw(img)
    if ruled:
        for y in range(260, H - 80, 62):
            d.line([(70, y), (W - 70, y)], fill=(205, 215, 235), width=2)
    d.line([(110, 0), (110, H)], fill=(235, 190, 190), width=2)
    return img


def write(img: Image.Image, xy, text: str, lv: dict, rng: random.Random, scale: float = 1.0) -> int:
    """Draw `text` letter by letter with small random rotation, size and baseline changes. Returns the end x."""
    x, y = xy
    base = lv["size"] * scale
    for ch in text:
        if ch == " ":
            x += base * 0.32 * rng.uniform(0.8, 1.5)
            continue
        size = max(14, int(base * (1 + rng.uniform(-lv["var"], lv["var"]))))
        font = ImageFont.truetype(str(FONTS / lv["font"]), size)
        pad = size
        tile = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
        ImageDraw.Draw(tile).text((pad // 2, pad // 3), ch, font=font, fill=lv["ink"] + (rng.randint(215, 255),))
        tile = tile.rotate(rng.uniform(-lv["rot"], lv["rot"]), resample=Image.BICUBIC)
        dy = rng.uniform(-lv["wander"], lv["wander"])
        img.paste(tile, (int(x - pad // 2), int(y + dy - pad // 3)), tile)
        x += font.getlength(ch) * rng.uniform(0.9, 1.05)
    return int(x)


def strike_word(img: Image.Image, x0: int, x1: int, y: int, lv: dict, rng: random.Random) -> None:
    d = ImageDraw.Draw(img)
    for _ in range(2):
        d.line([(x0, y + rng.randint(18, 30)), (x1, y + rng.randint(10, 24))], fill=lv["ink"], width=3)


def photo(img: Image.Image, lv: dict, rng: random.Random) -> Image.Image:
    """Make the page look like a phone photo: tilt, uneven light, soft focus, sensor noise."""
    img = img.rotate(rng.choice([-1, 1]) * lv["tilt"], resample=Image.BICUBIC, expand=False, fillcolor=(70, 68, 64))
    px = img.load()
    shade = rng.uniform(0.12, 0.30) if lv["tilt"] > 1 else 0.08       # darker toward one corner
    for yy in range(0, H, 2):
        for xx in range(0, W, 2):
            f = 1 - shade * (xx / W * 0.7 + yy / H * 0.5)
            r, g, b = px[xx, yy]
            n = rng.randint(-lv["noise"], lv["noise"])
            c = (int(r * f) + n, int(g * f) + n, int(b * f) + n)
            for dx in (0, 1):
                for dy in (0, 1):
                    if xx + dx < W and yy + dy < H:
                        px[xx + dx, yy + dy] = tuple(max(0, min(255, v)) for v in c)
    img = img.filter(ImageFilter.GaussianBlur(lv["blur"]))
    if lv["q"] < 70:                                                   # a phone that downscaled it
        img = img.resize((int(W * 0.8), int(H * 0.8)), Image.LANCZOS)
    return img


def title(img: Image.Image, hospital: str, name: str) -> None:
    """A printed letterhead, as on real stationery; everything below it is handwritten."""
    d = ImageDraw.Draw(img)
    d.text((W // 2, 70), hospital, font=ImageFont.truetype(str(FONTS / "arialbd.ttf"), 34), fill=(30, 30, 30), anchor="mm")
    d.text((W // 2, 130), name, font=ImageFont.truetype(str(FONTS / "arialbd.ttf"), 44), fill=(20, 60, 90), anchor="mm")
    d.line([(70, 175), (W - 70, 175)], fill=(30, 30, 30), width=3)


def rows(img, lv, rng, items, y0=215, step=62, x=140):
    y = y0
    for text in items:
        end = write(img, (x, y), text, lv, rng)
        if lv["strike"] and rng.random() < 0.18 and len(text) > 14:     # a crossed-out slip, then the right word
            strike_word(img, end - 130, end - 10, y, lv, rng)
            end = write(img, (end + 12, y), text.split()[-1], lv, rng)
        y += step
    return y


def prescription(lv, rng):
    img = paper(rng, True)
    title(img, HOSPITAL, "PRESCRIPTION")
    items = [f"Name: {PATIENT}   Age: {AGE} / M", f"Date: {dmy(DIS)}", f"Diagnosis: {DIAG}", "Rx"]
    y = rows(img, lv, rng, items)
    y = rows(img, lv, rng, [f"{i + 1}) {n}   {f}" for i, (n, f) in enumerate(MEDS)], y0=y + 10)
    rows(img, lv, rng, ["Review after 7 days", f"{DOCTOR}  MS (Gen Surg)"], y0=y + 80)
    return img


def bill(lv, rng):
    img = paper(rng, True)
    title(img, HOSPITAL, "FINAL HOSPITAL BILL")
    head = [f"Bill No: {BILL_NO}", f"Patient: {PATIENT}   Age: {AGE}", f"Policy No: {POLICY}",
            f"Admitted: {dmy(ADM)}   Discharged: {dmy(DIS)}", "Room: Semi-private"]
    y = rows(img, lv, rng, head, step=58)
    y = rows(img, lv, rng, [f"Room rent  Rs. {RATE} per day x {NIGHTS} days"], y0=y + 6, step=58)
    y = rows(img, lv, rng, [f"{d} ..... {a:,}" for d, a in LINES], y0=y + 6, step=58)
    rows(img, lv, rng, [f"TOTAL BILL AMOUNT  Rs. {TOTAL:,}"], y0=y + 24)
    return img


def summary(lv, rng):
    img = paper(rng, True)
    title(img, HOSPITAL, "DISCHARGE SUMMARY")
    items = [f"Patient: {PATIENT}   DOB: {dmy(DOB)}", f"Policy No: {POLICY}", f"Diagnosis: {DIAG}",
             f"Procedure: {PROC}", f"Date of admission: {dmy(ADM)}", f"Date of discharge: {dmy(DIS)}",
             f"Length of stay: {NIGHTS} nights", "Hospital course: uneventful recovery,", "tolerating oral diet, wound clean.",
             "Discharge advice: rest, review in 7 days.", f"{DOCTOR}"]
    rows(img, lv, rng, items)
    return img


DOCS = {"prescription": prescription, "bill": bill, "discharge_summary": summary}


def main() -> None:
    for i, (name, lv) in enumerate(LEVELS.items()):
        folder = OUT / name
        folder.mkdir(parents=True, exist_ok=True)
        for j, (doc, fn) in enumerate(DOCS.items()):
            rng = random.Random(1000 * (i + 1) + j)
            photo(fn(lv, rng), lv, rng).save(folder / f"{doc}.jpg", quality=lv["q"])
        print(name, sorted(p.name for p in folder.iterdir()))
    out = ROOT / "data" / "handwritten_truth.json"
    out.write_text(json.dumps(TRUTH, indent=2, ensure_ascii=False), encoding="utf-8")
    print("answer key:", out)


if __name__ == "__main__":
    main()
