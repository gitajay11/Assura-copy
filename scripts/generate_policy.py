"""Render clauses.json into policy.pdf. Section N lands on page N, so cited page numbers are real."""
import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

import yaml

ROOT = Path(__file__).resolve().parents[1]
POLICY_DIR = ROOT / "backend" / "app" / "policy"


def footer(canvas, doc):
    canvas.setFont("Helvetica", 8)
    canvas.drawString(18 * mm, 10 * mm, "Assura Shield Health Policy (SYNTHETIC - demo use only)")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")


def main() -> None:
    data = json.loads((POLICY_DIR / "clauses.json").read_text(encoding="utf-8"))
    rules = yaml.safe_load((POLICY_DIR / "rules.yaml").read_text(encoding="utf-8"))
    st = getSampleStyleSheet()
    story = [
        Paragraph(escape(data["policy_name"]), st["Title"]),
        Spacer(1, 8 * mm),
        Paragraph("Policy Wording - Version " + escape(data["version"]), st["Heading2"]),
        Paragraph("This is a synthetic policy created for the Assura hackathon demo. "
                  "It is not a real insurance product.", st["BodyText"]),
        Spacer(1, 6 * mm),
        Paragraph("Contents", st["Heading3"]),
    ]
    for sec, title in data["sections"].items():
        story.append(Paragraph(f"Section {sec}: {escape(title)} (page {sec})", st["BodyText"]))
    story.append(PageBreak())

    secs = list(data["sections"].items())
    for i, (sec, title) in enumerate(secs):
        story.append(Paragraph(f"Section {sec}: {escape(title)}", st["Heading1"]))
        for c in [c for c in data["clauses"] if c["section"] == sec]:
            assert c["page"] == int(sec), f"clause {c['clause_id']} page must equal section number"
            story.append(Paragraph(f"<b>{c['clause_id']} {escape(c['title'])}</b>", st["Heading3"]))
            story.append(Paragraph(escape(c["text"]), st["BodyText"]))
            story.append(Spacer(1, 3 * mm))
        if sec == "8":
            story.append(Paragraph("<b>Annexure I - Non-payable items</b>", st["Heading3"]))
            story.append(Paragraph(escape("; ".join(rules["non_payables"])), st["BodyText"]))
        if i < len(secs) - 1:
            story.append(PageBreak())

    out = POLICY_DIR / "policy.pdf"
    SimpleDocTemplate(str(out), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                      topMargin=18 * mm, bottomMargin=18 * mm).build(
        story, onFirstPage=footer, onLaterPages=footer)
    print("wrote", out)


if __name__ == "__main__":
    main()
