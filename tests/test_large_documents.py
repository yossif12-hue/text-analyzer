"""Integration coverage for realistic 200-page document uploads."""
from functools import lru_cache

import pytest
from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader
from fastapi.testclient import TestClient

from app.main import app
from tests.generate_stress_fixtures import generate_all

client = TestClient(app)


@lru_cache(maxsize=1)
def fixtures():
    return generate_all()


def _upload(key):
    path = fixtures()[key]
    with path.open("rb") as f:
        response = client.post("/api/analyze/file", files={"file": (path.name, f)})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["source"]["filename"] == path.name
    assert result["stats"]["words"] > 1_000
    assert "analysis_marker" not in result["source"]["text"]  # exact extracted payload is returned
    return result["source"]["text"]


def test_upload_and_analyze_200_page_pdf():
    path = fixtures()["pdf"]
    assert len(PdfReader(path).pages) == 200
    text = _upload("pdf")
    assert "Stress test PDF page 001" in text
    assert "Stress test PDF page 200" in text
    assert text.count("quality review") >= 6_000


def test_upload_and_analyze_200_page_docx():
    path = fixtures()["docx"]
    doc = Document(path)
    assert sum(p.text.startswith("Stress test Word page") for p in doc.paragraphs) == 200
    text = _upload("docx")
    assert "Stress test Word page 001" in text
    assert "Stress test Word page 200" in text
    assert text.count("اختبار ضغط") >= 1_300


def test_upload_and_analyze_200_sheet_dense_xlsx():
    path = fixtures()["xlsx"]
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        assert len(wb.worksheets) == 200
        assert sum(1 for ws in wb.worksheets for row in ws.iter_rows(values_only=True)
                   for value in row if value is not None) >= 60_000
    finally:
        wb.close()
    text = _upload("xlsx")
    assert "Page_001" in text and "Page_200" in text
    assert "page 200 row 25 col 12" in text
    assert text.count("sample data") >= 50_000
