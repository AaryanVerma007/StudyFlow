"""Build printable study packs from the exact items saved with a practice set."""
from io import BytesIO
from pathlib import Path
import re
import unicodedata
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer,
)

FONTS = Path(__file__).parent / "fonts"
for name, face in (("Study", "DejaVuSans"), ("StudyBold", "DejaVuSans-Bold")):
    pdfmetrics.registerFont(TTFont(name, str(FONTS / f"{face}.ttf")))
INK, PURPLE, MUTED = "#25243E", "#6243CE", "#555973"


def safe_part(value, fallback):
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_")[:56].rstrip("_") or fallback


def filename(course, topic):
    return f"{safe_part(course, 'StudyFlow')}_{safe_part(topic, 'Review')}_Practice.pdf"


def text(value, size=10.5, color=INK, bold=False, space=5, **kwargs):
    style = ParagraphStyle("line", fontName="StudyBold" if bold else "Study", fontSize=size,
                           leading=size*1.46, textColor=HexColor(color), spaceAfter=space, **kwargs)
    # The renderer understands XML tags. Treat every note and filename as plain text.
    cleaned = " ".join(str(value).split())
    return Paragraph(escape(cleaned), style)


def decoration(pdf, doc):
    width, height = A4
    pdf.saveState()
    pdf.setFillColor(HexColor(PURPLE))
    pdf.roundRect(45, height-54, 24, 24, 6, stroke=0, fill=1)
    pdf.setFont("StudyBold", 11)
    pdf.setFillColor(HexColor("#FFFFFF"))
    pdf.drawString(49, height-46, "SF")
    pdf.setFillColor(HexColor(INK))
    pdf.setFont("StudyBold", 13)
    pdf.drawString(78, height-47, "StudyFlow")
    pdf.setFillColor(HexColor(MUTED))
    pdf.setFont("StudyBold", 8.5)
    pdf.drawRightString(width-45, height-46, getattr(doc, "label", "PRACTICE SET"))
    pdf.setStrokeColor(HexColor("#DCD9F0"))
    pdf.line(45, height-66, width-45, height-66)
    pdf.line(45, 48, width-45, 48)
    pdf.setFont("Study", 8.5)
    pdf.drawString(45, 30, "StudyFlow   /   Personal study material")
    pdf.drawRightString(width-45, 30, f"Page {doc.page}")
    pdf.restoreState()


def section(label, title):
    return [text(label, 9, PURPLE, True, 3, keepWithNext=True),
            text(title, 20, INK, True, 13, keepWithNext=True)]


def rule():
    return HRFlowable(width="100%", color=HexColor("#E3E0F2"), thickness=0.65,
                      spaceBefore=6, spaceAfter=13)


def practice_pdf(course, topic, items):
    stream = BytesIO()
    pdf = SimpleDocTemplate(stream, pagesize=A4, title=f"{course} - {topic} - Practice",
                            author="StudyFlow", leftMargin=40, rightMargin=40,
                            topMargin=77, bottomMargin=57)
    story = [text(course, 11, PURPLE, True, 3, keepWithNext=True),
             text(topic, 24, INK, True, 3, keepWithNext=True),
             text(f"{len(items)} practice item{'s' if len(items) != 1 else ''}   /   "
                  "Try each question before checking the answers.", 10, MUTED, space=19)]
    story.extend(section("PART 01", "Questions & hints"))
    for i, item in enumerate(items, 1):
        group = [text(f"{i:02d}    {item['prompt']}", 11.5, INK, True, 7)]
        for j, hint in enumerate(item.get("hints", []), 1):
            group.append(text(f"Hint {j}     {hint}", 10, MUTED, leftIndent=22))
        group.extend([Spacer(1, 4), rule()])
        story.append(KeepTogether(group))

    # Small subsets can share a sheet. Longer sets get a separate answer section.
    story.append(PageBreak() if len(items) > 2 else Spacer(1, 14))
    story.extend(section("PART 02", "Flashcards & explanations"))
    for i, item in enumerate(items, 1):
        group = [text(f"CARD {i:02d}    /    FRONT", 8.5, PURPLE, True, 3),
                 text(item["front"], 12.5, INK, True, 7),
                 text("BACK", 8.5, PURPLE, True, 2),
                 text(item["answer"], space=8),
                 text("EXPLANATION", 8.5, PURPLE, True, 2),
                 text(item["explanation"])]
        if item.get("context"):
            group.append(text(item["context"]))
        group.extend([text(f"Source    {item['filename']}   /   page {item['page']}", 9, MUTED),
                      rule()])
        story.append(KeepTogether(group))
    pdf.build(story, onFirstPage=decoration, onLaterPages=decoration)
    stream.seek(0)
    return stream


def explanation_pdf(guide):
    stream = BytesIO()
    pdf = SimpleDocTemplate(
        stream,
        pagesize=A4,
        title=guide["title"] + " – Explanation",
        author="StudyFlow",
        leftMargin=40,
        rightMargin=40,
        topMargin=77,
        bottomMargin=57,
    )
    pdf.label = "REVISION GUIDE"
    story = [
        text(guide["courseName"], 11, PURPLE, True, 3, keepWithNext=True),
        text(guide["title"], 23, INK, True, 5, keepWithNext=True),
        text("Source material", 9, PURPLE, True, 3, keepWithNext=True),
    ]
    story.extend(text(name, 10, MUTED, space=3) for name in guide["sources"])
    story.append(text("Generated by local AI. Check the cited passages as you revise.", 9, MUTED))
    story.extend([Spacer(1, 12), rule()])
    for n, item in enumerate(guide["sections"], 1):
        term = item["term"]
        heading = text(f"{n:02d}    {term}", 15, PURPLE, True, 10, keepWithNext=True)
        style = ParagraphStyle(
            "guide", fontName="Study", fontSize=11, leading=17, textColor=HexColor(INK), spaceAfter=10
        )
        parts = re.split("(" + re.escape(term) + ")", item["explanation"], flags=re.I)
        body = Paragraph(
            "".join(
                escape(part)
                if i % 2 == 0
                else '<font name="StudyBold" backColor="#FFF1B8">' + escape(part) + "</font>"
                for i, part in enumerate(parts)
            ),
            style,
        )
        topic = [heading, body]
        if item["example"]:
            topic.extend(
                [
                    text("Example", 10, PURPLE, True, 3, keepWithNext=True),
                    text(item["example"], 10.5, space=9),
                ]
            )
        if item["recall"]:
            topic.append(
                text(
                    "Check your understanding   /   " + item["recall"],
                    10,
                    INK,
                    True,
                    10,
                    leftIndent=10,
                    rightIndent=10,
                    backColor=HexColor("#F2F0FF"),
                    borderPadding=5,
                )
            )
        excerpt = item.get("primaryExcerpt", item["excerpt"])
        if item["example"] != excerpt:
            topic.append(text(excerpt, 9.5, MUTED, space=4))
        source = "   /   ".join(v for v in (item["filename"], item["unit"], f"p. {item['page']}") if v)
        topic.extend([text(source, 9, PURPLE, True), rule()])
        story.append(KeepTogether(topic))
    pdf.build(story, onFirstPage=decoration, onLaterPages=decoration)
    stream.seek(0)
    name = (
        safe_part(guide["courseName"], "Course")
        + "_"
        + safe_part(guide["title"], "Notes")
        + "_Explanation.pdf"
    )
    return stream, name
