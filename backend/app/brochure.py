"""A plan as a printable brochure, and a patient's own policy as a document (PDF), made from the same terms the portal shows and the rules engine enforces."""
from datetime import date
from io import BytesIO
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import BaseDocTemplate, Frame, KeepTogether, NextPageTemplate, PageTemplate, Paragraph, Spacer, Table, TableStyle

from . import claims, purchase
from .assistant import rs, spoken_dates

BRAND, DEEP, INK, MUTED, LINE, TINT = (HexColor(c) for c in ("#0369a1", "#082f49", "#0f172a", "#475569", "#cbd5e1", "#f0f9ff"))
W, H = A4
M = 18 * mm
BODY = W - 2 * M
COVER = 78 * mm                       # height of the coloured band on the first page
AGE_BANDS = [(18, 34), (35, 44), (45, 54), (55, 65)]      # must follow the steps in purchase.premium


def _style(name, size, lead, color=INK, bold=False, **kw):
    return ParagraphStyle(name, fontName="Helvetica-Bold" if bold else "Helvetica", fontSize=size, leading=lead, textColor=color, **kw)


H2 = _style("h2", 14, 18, DEEP, True, spaceBefore=16, spaceAfter=7)
H3 = _style("h3", 10.5, 14, BRAND, True, spaceBefore=8, spaceAfter=2)
TEXT = _style("text", 9.5, 13.5)
SMALL = _style("small", 8.5, 12, MUTED)
STRONG = _style("strong", 11, 14.5, INK, True)
CLAUSE = _style("clause", 9.5, 13.5, INK, True, spaceBefore=4)
HEAD = _style("head", 8.5, 12, white, True)


def _p(text, style=TEXT) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def _grid(rows, widths, header=False, extra=()) -> Table:
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                           ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.6, LINE), *([("BACKGROUND", (0, 0), (-1, 0), BRAND)] if header else []), *extra]))
    return t


def _latin(text) -> bool:
    """The built-in PDF fonts only draw Western letters."""
    return str(text).isascii()


def _terms(d: dict, extra: list = ()) -> list:
    """The sections both documents share, from claims.policy_terms. `extra` goes before the hospitals."""
    cell = lambda b: [_p(b["label"], SMALL), _p(b["value"], STRONG), _p(f'{b["detail"]} [clause {b["clause_id"]}]', SMALL)]
    cells = [cell(b) for b in d["benefits"]]
    cells += [""] * (len(cells) % 2)
    benefits = _grid([cells[i:i + 2] for i in range(0, len(cells), 2)], [BODY / 2] * 2,
                     extra=[("BACKGROUND", (0, 0), (-1, -1), TINT), ("INNERGRID", (0, 0), (-1, -1), 5, white), ("LINEBELOW", (0, 0), (-1, -1), 5, white)])
    waits = _grid([[_p("Applies to", HEAD), _p("Wait", HEAD)]] +
                  [[[_p(w["label"], STRONG), _p(f'{w["detail"]} [clause {w["clause_id"]}]', SMALL)], _p(w["value"], STRONG)] for w in d["waiting_periods"]],
                  [BODY - 40 * mm, 40 * mm], header=True)
    story = [KeepTogether([_p("What the plan covers", H2), benefits]),
             KeepTogether([_p("Waiting periods", H2), waits]),
             KeepTogether([_p("Not covered", H2), _p(" and ".join(", ".join(x.replace("_", " ") for x in d["exclusions"]).rsplit(", ", 1)).capitalize() + " treatment. The exceptions are in clause 4.1.")]),
             *extra,
             KeepTogether([_p(f'Cashless hospitals ({len(d["network"])})', H2),
                           _grid([[_p(h["name"], STRONG), _p(h["address"])] for h in d["network"]], [BODY / 2] * 2)])]
    section, heading = None, [_p("Policy wording", H2)]
    for cl in d["clauses"]:
        block = heading + ([_p(cl["section"], H3)] if cl["section"] != section else [])
        section, heading = cl["section"], []
        story.append(KeepTogether(block + [_p(f'{cl["clause_id"]}  {cl["title"]}', CLAUSE), _p(cl["text"], SMALL)]))
    return story


def plan_pdf(plan: str, age: Optional[int] = None) -> bytes:
    """The brochure for one plan; with an age, the premium for that age is the one on the front. ValueError if unknown."""
    spec = next((p for p in purchase.PLANS if p["plan"] == plan), None)
    if not spec:
        raise ValueError("Plan not found")
    d = claims.policy_terms(dict(plan=plan, sum_insured=spec["sum_insured"]))
    price = purchase.premium(spec["base_premium"], age if age is not None else AGE_BANDS[0][0])
    mine = [i for i, (a, b) in enumerate(AGE_BANDS, 1) if age is not None and a <= age <= b]
    prices = _grid([[_p("Age", HEAD), _p("Yearly premium", HEAD)]] +
                   [[_p(f"{a} to {b}"), _p(rs(purchase.premium(spec["base_premium"], a)), STRONG)] for a, b in AGE_BANDS],
                   [BODY / 2] * 2, header=True, extra=[("BACKGROUND", (0, i), (-1, i), TINT) for i in mine])
    premium = KeepTogether([_p("Premium by age", H2), prices, Spacer(1, 4),
                            _p("Indicative, for one year, including tax. The exact premium is shown when you buy.", SMALL)])
    return _build(plan, "Health insurance plan brochure", spec["tagline"],
                  [("Cover for one year", rs(spec["sum_insured"])), (f"Yearly premium at age {age}" if age is not None else "Yearly premium from", rs(price))],
                  _terms(d, [premium]), plan)


def policy_pdf(p: dict) -> bytes:
    """One of the patient's own policies (the dict from claims.patient_policy_detail): the schedule, then the terms."""
    day = spoken_dates
    rows = [("Policy number", p["policy_no"]), ("Policy holder", p["holder_name"] if _latin(p["holder_name"]) else "As shown in the patient portal"),
            ("Date of birth", day(p["dob"])), ("Gender", {"F": "Female", "M": "Male"}.get(p["gender"], "Other")), ("Insurer", p["provider_name"]),
            ("Covered since", day(p["inception_date"])), ("Current policy period", f'{day(p["period_start"])} to {day(p["period_end"])}'), ("Status", p["status"]),
            ("Declared pre-existing conditions", ", ".join(p["declared_ped"]) or "None declared"),
            (f"Cover remaining on {day(date.today().isoformat())}", f'{rs(p["remaining"])} of {rs(p["sum_insured"])}')]
    schedule = [_p("Policy schedule", H2), _grid([[_p(k), _p(v, STRONG)] for k, v in rows], [BODY * 0.42, BODY * 0.58])]
    return _build(p["plan"], "Health insurance policy", p["provider_name"],
                  [("Policy number", p["policy_no"]), ("Sum insured", rs(p["sum_insured"]))], schedule + _terms(p), p["policy_no"])


def _build(title: str, kind: str, subtitle: str, stats: list, story: list, foot: str) -> bytes:
    def cover(c, doc):
        c.setFillColor(DEEP); c.rect(0, H - COVER, W, COVER, stroke=0, fill=1)
        c.setFillColor(BRAND); c.rect(0, H - 2.5 * mm, W, 2.5 * mm, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont("Helvetica-Bold", 13); c.drawString(M, H - 18 * mm, "Assura")
        c.setFont("Helvetica", 9); c.drawRightString(W - M, H - 18 * mm, kind)
        c.setFont("Helvetica-Bold", 28); c.drawString(M, H - 38 * mm, title)
        c.setFont("Helvetica", 12); c.drawString(M, H - 46 * mm, subtitle)
        for x, (label, value) in zip((M, M + BODY / 2), stats):
            c.setFont("Helvetica", 9); c.drawString(x, H - 61 * mm, label)
            c.setFont("Helvetica-Bold", 18); c.drawString(x, H - 69 * mm, value)
        footer(c, doc)

    def footer(c, doc):
        c.setStrokeColor(LINE); c.line(M, 14 * mm, W - M, 14 * mm)
        c.setFillColor(MUTED); c.setFont("Helvetica", 8)
        c.drawString(M, 9.5 * mm, "Demo product with synthetic data. Not an offer of insurance.")
        c.drawRightString(W - M, 9.5 * mm, f"{foot}  |  Page {doc.page}")

    out = BytesIO()
    doc = BaseDocTemplate(out, pagesize=A4, title=f"{title} - {kind}", author="Assura", subject=kind)
    frame = lambda top: Frame(M, 18 * mm, BODY, H - top - 18 * mm, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate("cover", [frame(COVER + 2 * mm)], onPage=cover), PageTemplate("rest", [frame(16 * mm)], onPage=footer)])
    doc.build([NextPageTemplate("rest"), *story])
    return out.getvalue()
