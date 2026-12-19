"""Generate dense 200-page upload fixtures for integration/stress testing."""
from __future__ import annotations

from pathlib import Path
from io import BytesIO

from docx import Document
from openpyxl import Workbook
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1] / "test_fixtures"
PAGES = 200


def make_pdf(path: Path) -> None:
    pdf = canvas.Canvas(str(path), pagesize=A4, pageCompression=1)
    for page in range(1, PAGES + 1):
        pdf.setFont("Helvetica", 10)
        pdf.drawString(42, 805, f"Stress test PDF page {page:03d} of 200 — bilingual corpus")
        for row in range(1, 36):
            pdf.drawString(42, 780 - row * 20,
                f"Page {page:03d} row {row:02d}: reliable document extraction, sample words, "
                "quality review, test marker and text analysis.")
        pdf.showPage()
    pdf.save()


def make_docx(path: Path) -> None:
    doc = Document()
    for page in range(1, PAGES + 1):
        doc.add_heading(f"Stress test Word page {page:03d} of 200", level=1)
        for row in range(1, 8):
            doc.add_paragraph(
                f"Page {page:03d}, paragraph {row:02d}: reliable document extraction, "
                "sample words, quality review, test marker and text analysis. "
                "اختبار ضغط للمستند واستخراج النص العربي والإنجليزي."
            )
        if page < PAGES:
            doc.add_page_break()
    doc.save(path)


def make_xlsx(path: Path) -> None:
    wb = Workbook(write_only=True)
    for page in range(1, PAGES + 1):
        ws = wb.create_sheet(title=f"Page_{page:03d}")
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 1
        ws.page_setup.orientation = "landscape"
        ws.append([f"Stress test Excel page {page:03d} of 200"] +
                  [f"Column_{n:02d}" for n in range(1, 13)])
        for row in range(1, 26):
            ws.append([f"page{page:03d}_row{row:02d}"] + [
                f"page {page} row {row} col {col}: sample data and quality marker"
                for col in range(1, 13)
            ])
    wb.save(path)


def generate_all(root: Path = ROOT) -> dict[str, Path]:
    root.mkdir(parents=True, exist_ok=True)
    paths = {
        "pdf": root / "stress_200_pages.pdf",
        "docx": root / "stress_200_pages.docx",
        "xlsx": root / "stress_200_pages.xlsx",
    }
    make_pdf(paths["pdf"])
    make_docx(paths["docx"])
    make_xlsx(paths["xlsx"])
    assert len(PdfReader(paths["pdf"]).pages) == PAGES
    return paths


if __name__ == "__main__":
    for fmt, path in generate_all().items():
        print(f"{fmt}: {path} ({path.stat().st_size:,} bytes)")
