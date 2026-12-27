from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

source = Path("docs/discovery.md")
output = Path("docs/discovery-preview.pdf")

font_path = Path("C:/Windows/Fonts/arial.ttf")
bold_path = Path("C:/Windows/Fonts/arialbd.ttf")
pdfmetrics.registerFont(TTFont("Arial", str(font_path)))
pdfmetrics.registerFont(TTFont("Arial-Bold", str(bold_path)))

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="BodyCustom", fontName="Arial", fontSize=7.5, leading=9, spaceAfter=2))
styles.add(ParagraphStyle(name="H1Custom", fontName="Arial-Bold", fontSize=15, leading=18, spaceAfter=8))
styles.add(ParagraphStyle(name="H2Custom", fontName="Arial-Bold", fontSize=11, leading=14, spaceBefore=7, spaceAfter=4))

def inline(text):
    text = escape(text)
    import re
    return re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", text)

lines = source.read_text(encoding="utf-8").splitlines()
story = []
i = 0

while i < len(lines):
    line = lines[i].strip()

    if not line:
        i += 1
        continue

    if line.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            if not all(set(c) <= set("-: ") for c in cells):
                rows.append([Paragraph(inline(c), styles["BodyCustom"]) for c in cells])
            i += 1
        if rows:
            table = Table(rows, colWidths=[75, 390], repeatRows=1)
            table.setStyle(TableStyle([
                ("GRID", (0,0), (-1,-1), 0.4, colors.grey),
                ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
                ("VALIGN", (0,0), (-1,-1), "TOP"),
                ("LEFTPADDING", (0,0), (-1,-1), 5),
                ("RIGHTPADDING", (0,0), (-1,-1), 5),
            ]))
            story.extend([table, Spacer(1, 5)])
        continue

    if line.startswith("# "):
        story.append(Paragraph(inline(line[2:]), styles["H1Custom"]))
    elif line.startswith("## "):
        story.append(Paragraph(inline(line[3:]), styles["H2Custom"]))
    elif line.startswith("- "):
        story.append(Paragraph("• " + inline(line[2:]), styles["BodyCustom"]))
    elif line[0].isdigit() and ". " in line[:4]:
        story.append(Paragraph(inline(line), styles["BodyCustom"]))
    else:
        story.append(Paragraph(inline(line), styles["BodyCustom"]))

    i += 1

doc = SimpleDocTemplate(
    str(output), pagesize=A4,
    rightMargin=42, leftMargin=42,
    topMargin=36, bottomMargin=36
)
doc.build(story)

from pypdf import PdfReader
print("PDF created:", output)
print("Page count:", len(PdfReader(str(output)).pages))
