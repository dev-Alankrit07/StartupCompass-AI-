"""PDF export for the shared StartupCompass report document model."""

import os
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont
from reportlab.pdfbase.pdfdoc import PDFError
from reportlab.pdfbase.pdfmetrics import FontError
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)
from reportlab.platypus.doctemplate import LayoutError


class ReportExportError(ValueError):
    """Raised when PDF rendering cannot complete safely."""


def _register_font_family():
    windows = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    candidates = [
        (windows / "arial.ttf", windows / "arialbd.ttf"),
        (windows / "segoeui.ttf", windows / "segoeuib.ttf"),
        (
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ),
    ]
    for regular, bold in candidates:
        if regular.is_file() and bold.is_file():
            try:
                if "CompassSans" not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont("CompassSans", str(regular)))
                if "CompassSans-Bold" not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont("CompassSans-Bold", str(bold)))
                return "CompassSans", "CompassSans-Bold", True
            except (OSError, TTFError, ValueError):
                continue
    return "Helvetica", "Helvetica-Bold", False


def _pdf_text(value, supports_unicode):
    text = str(value or "")
    sanitized = []
    unicode_widths = (
        pdfmetrics.getFont("CompassSans").face.charWidths
        if supports_unicode
        else set()
    )
    for character in text:
        codepoint = ord(character)
        if not (
            character in "\n\r\t"
            or 0x20 <= codepoint <= 0xD7FF
            or 0xE000 <= codepoint <= 0xFFFD
            or 0x10000 <= codepoint <= 0x10FFFF
        ):
            continue
        if not supports_unicode:
            character = character.encode("cp1252", errors="replace").decode("cp1252")
        elif (
            codepoint > 0xFFFF
            or codepoint not in unicode_widths
        ):
            character = "?"
        sanitized.append(character)
    return "".join(sanitized)


def _paragraph(value, style, supports_unicode):
    safe = escape(_pdf_text(value, supports_unicode)).replace("\n", "<br/>")
    return Paragraph(safe, style)


class _NumberedCanvas:
    def __new__(cls, *args, **kwargs):
        from reportlab.pdfgen.canvas import Canvas

        class NumberedCanvasImpl(Canvas):
            def __init__(self, *canvas_args, **canvas_kwargs):
                super().__init__(*canvas_args, **canvas_kwargs)
                self._saved_page_states = []

            def showPage(self):
                self._saved_page_states.append(dict(self.__dict__))
                self._startPage()

            def save(self):
                total = len(self._saved_page_states)
                for state in self._saved_page_states:
                    self.__dict__.update(state)
                    self.saveState()
                    self.setFont(font_name, 8)
                    self.setFillColor(colors.HexColor("#737b8c"))
                    self.drawRightString(
                        letter[0] - 0.65 * inch,
                        0.38 * inch,
                        f"Page {self._pageNumber} of {total}",
                    )
                    self.restoreState()
                    Canvas.showPage(self)
                Canvas.save(self)

        font_name = kwargs.pop("footer_font", "Helvetica")
        return NumberedCanvasImpl(*args, **kwargs)


def render_pdf(report):
    output = BytesIO()
    regular, bold, supports_unicode = _register_font_family()
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="CompassTitle",
            parent=styles["Title"],
            fontName=bold,
            fontSize=25,
            leading=31,
            textColor=colors.HexColor("#24205d"),
            alignment=TA_CENTER,
            spaceAfter=18,
        )
    )
    styles.add(
        ParagraphStyle(
            name="CompassSection",
            parent=styles["Heading1"],
            fontName=bold,
            fontSize=16,
            leading=20,
            textColor=colors.HexColor("#5145cd"),
            spaceBefore=14,
            spaceAfter=8,
            keepWithNext=True,
        )
    )
    styles.add(
        ParagraphStyle(
            name="CompassSubheading",
            parent=styles["Heading2"],
            fontName=bold,
            fontSize=10,
            leading=13,
            textColor=colors.HexColor("#24205d"),
            spaceBefore=8,
            spaceAfter=4,
            keepWithNext=True,
        )
    )
    styles.add(
        ParagraphStyle(
            name="CompassBody",
            parent=styles["BodyText"],
            fontName=regular,
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#252b3b"),
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            name="CompassSmall",
            parent=styles["BodyText"],
            fontName=regular,
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#4b5365"),
        )
    )
    styles.add(
        ParagraphStyle(
            name="CompassCellHeader",
            parent=styles["BodyText"],
            fontName=bold,
            fontSize=7,
            leading=9,
            textColor=colors.white,
        )
    )
    styles.add(
        ParagraphStyle(
            name="CompassCell",
            parent=styles["BodyText"],
            fontName=regular,
            fontSize=7,
            leading=9,
            textColor=colors.HexColor("#252b3b"),
            wordWrap="CJK",
        )
    )
    styles.add(
        ParagraphStyle(
            name="CompassFieldLabel",
            parent=styles["BodyText"],
            fontName=bold,
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#322b83"),
        )
    )

    document = SimpleDocTemplate(
        output,
        pagesize=letter,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.8 * inch,
        bottomMargin=0.65 * inch,
        title=_pdf_text(report["title"], supports_unicode),
        author="StartupCompass AI",
        subject="Startup planning report",
    )
    story = [
        Spacer(1, 1.4 * inch),
        _paragraph("STARTUPCOMPASS AI", styles["CompassSubheading"], supports_unicode),
        Spacer(1, 0.25 * inch),
        _paragraph(report["title"], styles["CompassTitle"], supports_unicode),
        _paragraph(report["idea_name"], styles["Heading2"], supports_unicode),
        Spacer(1, 0.12 * inch),
        _paragraph(
            f'Generated {report["generated_at"]}',
            styles["CompassBody"],
            supports_unicode,
        ),
        Spacer(1, 0.35 * inch),
        _paragraph(report["disclaimer"], styles["CompassBody"], supports_unicode),
        PageBreak(),
        _paragraph("Contents", styles["CompassSection"], supports_unicode),
    ]

    for index, section in enumerate(report["sections"], start=1):
        story.append(
            _paragraph(f'{index}. {section["title"]}', styles["CompassBody"], supports_unicode)
        )
    for note in report.get("coverage_notes", []):
        story.append(_paragraph(note, styles["CompassSmall"], supports_unicode))
    story.append(PageBreak())

    for section in report["sections"]:
        story.append(
            _paragraph(section["title"], styles["CompassSection"], supports_unicode)
        )
        for paragraph in section["paragraphs"]:
            story.append(_paragraph(paragraph, styles["CompassBody"], supports_unicode))
        if section["fields"]:
            rows = [
                [
                    _paragraph(field["label"], styles["CompassFieldLabel"], supports_unicode),
                    _paragraph(field["value"], styles["CompassCell"], supports_unicode),
                ]
                for field in section["fields"]
            ]
            story.append(_make_table(rows, document.width, 2, label_column=True))
            story.append(Spacer(1, 7))
        for item_list in section["lists"]:
            if not item_list["items"]:
                continue
            story.append(
                _paragraph(item_list["title"], styles["CompassSubheading"], supports_unicode)
            )
            for item in item_list["items"]:
                story.append(
                    _paragraph(f"- {item}", styles["CompassBody"], supports_unicode)
                )
        for table in section["tables"]:
            if not table["rows"]:
                continue
            story.append(_paragraph(table["title"], styles["CompassSubheading"], supports_unicode))
            header = [
                _paragraph(value, styles["CompassCellHeader"], supports_unicode)
                for value in table["headers"]
            ]
            rows = [header]
            rows.extend(
                [
                    _paragraph(value, styles["CompassCell"], supports_unicode)
                    for value in row
                ]
                for row in table["rows"]
            )
            story.append(_make_table(rows, document.width, len(table["headers"])))
            story.append(Spacer(1, 8))

    def draw_page(canvas, _document):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#5145cd"))
        canvas.setFont(bold, 8)
        canvas.drawString(0.65 * inch, letter[1] - 0.48 * inch, "StartupCompass AI")
        canvas.setStrokeColor(colors.HexColor("#e7e9f0"))
        canvas.line(
            0.65 * inch,
            letter[1] - 0.56 * inch,
            letter[0] - 0.65 * inch,
            letter[1] - 0.56 * inch,
        )
        canvas.setFillColor(colors.HexColor("#737b8c"))
        canvas.setFont(regular, 7)
        canvas.drawString(
            0.65 * inch,
            0.38 * inch,
            "Estimates based on saved assumptions; not a guarantee.",
        )
        canvas.restoreState()

    try:
        document.build(
            story,
            onFirstPage=draw_page,
            onLaterPages=draw_page,
            canvasmaker=lambda *args, **kwargs: _NumberedCanvas(
                *args, footer_font=regular, **kwargs
            ),
        )
    except (OSError, ValueError, UnicodeError, PDFError, FontError, LayoutError) as error:
        raise ReportExportError("The PDF report could not be generated.") from error
    return output.getvalue()


def _make_table(rows, width, columns, label_column=False):
    from reportlab.platypus import Table, TableStyle

    table = Table(
        rows,
        colWidths=[width / columns] * columns,
        repeatRows=1 if len(rows) > 1 else 0,
        splitByRow=1,
        splitInRow=1,
        hAlign="LEFT",
    )
    table_styles = [
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d9ddea")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    if label_column:
        table_styles.append(
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f0efff"))
        )
    else:
        table_styles.extend(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#5145cd")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f8fc")]),
            ]
        )
    table.setStyle(TableStyle(table_styles))
    return table
