"""Generates small sample files in every supported format (used by tests and demos)."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from docx import Document
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

GSU_TEXT = [
    "Georgia State University Graduate Admissions",
    "English Proficiency Requirements",
    "International applicants must demonstrate English proficiency through an approved test.",
    "The minimum IELTS Academic score required is 7.0 overall band. TOEFL iBT minimum is 80.",
]


def text_image(lines: list[str], size: tuple[int, int] = (1400, 500)) -> Image.Image:
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT, 36)
    line_y = 30
    for line in lines:
        draw.text((40, line_y), line, fill="black", font=font)
        line_y += 70
    return image


def make_pdf(path: Path, pages: list[list[str]]) -> Path:
    pdf = canvas.Canvas(str(path), pagesize=A4)
    for lines in pages:
        line_y = 800
        for line in lines:
            pdf.drawString(50, line_y, line)
            line_y -= 24
        pdf.showPage()
    pdf.save()
    return path


def make_scanned_pdf(path: Path, lines: list[str]) -> Path:
    """A PDF whose only content is an image (no text layer)."""
    buffer = io.BytesIO()
    text_image(lines).save(buffer, format="PNG")
    buffer.seek(0)
    pdf = canvas.Canvas(str(path), pagesize=A4)
    from reportlab.lib.utils import ImageReader

    pdf.drawImage(ImageReader(buffer), 20, 400, width=560, height=200)
    pdf.showPage()
    pdf.save()
    return path


def make_docx(path: Path) -> Path:
    doc = Document()
    doc.add_heading("Statement of Purpose", level=1)
    doc.add_paragraph("I am applying to the Master of Science program in Computer Science.")
    doc.add_heading("Research Interests", level=1)
    doc.add_paragraph("Information retrieval, hybrid search and natural language processing.")
    table = doc.add_table(rows=3, cols=2)
    table.rows[0].cells[0].text = "Course"
    table.rows[0].cells[1].text = "Grade"
    table.rows[1].cells[0].text = "Databases"
    table.rows[1].cells[1].text = "A"
    table.rows[2].cells[0].text = "Algorithms"
    table.rows[2].cells[1].text = "A-"
    doc.save(str(path))
    return path


def make_txt(path: Path) -> Path:
    path.write_text(
        "Travel notes\n\nFlight to Atlanta departs on March 3rd at 7:45 AM.\n"
        "Hotel confirmation number is ZX-90412.\n\nRemember to carry the passport.\n",
        encoding="utf-8",
    )
    return path


def make_csv(path: Path) -> Path:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["University", "City", "Tuition"])
        writer.writerow(["Georgia State University", "Atlanta", "12000"])
        writer.writerow(["University of Texas", "Austin", "15500"])
        writer.writerow(["Arizona State University", "Tempe", "14200"])
    return path


def make_xlsx(path: Path) -> Path:
    workbook = Workbook()
    budget_sheet = workbook.active
    budget_sheet.title = "Expenses"
    budget_sheet.append(["Item", "Amount", "Month"])
    budget_sheet.append(["Rent", 950, "January"])
    budget_sheet.append(["Groceries", 310, "January"])
    savings_sheet = workbook.create_sheet("Savings")
    savings_sheet.append(["Goal", "Target"])
    savings_sheet.append(["Emergency fund", 5000])
    workbook.save(str(path))
    return path


def make_png(path: Path, lines: list[str] | None = None) -> Path:
    text_image(lines or ["IELTS Academic overall band 7.0", "Georgia State University"]).save(path)
    return path


def make_all(directory: Path) -> dict[str, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    return {
        "pdf": make_pdf(
            directory / "Georgia_State_University_Graduate_Admissions.pdf",
            [GSU_TEXT, ["Page two: application deadline is December 1."]],
        ),
        "scanned_pdf": make_scanned_pdf(
            directory / "scanned_letter.pdf",
            ["Scanned offer letter", "Scholarship amount 5000 dollars"],
        ),
        "docx": make_docx(directory / "SOP_Draft_v3.docx"),
        "txt": make_txt(directory / "travel_notes.txt"),
        "csv": make_csv(directory / "universities.csv"),
        "xlsx": make_xlsx(directory / "budget.xlsx"),
        "png": make_png(directory / "IELTS_Screenshot.png"),
    }
