from io import BytesIO
import asyncio
import re
from zipfile import ZIP_DEFLATED, ZipFile

from docx import Document
from fastapi.testclient import TestClient
from openpyxl import Workbook
from pptx import Presentation

from app.main import MAX_REQUEST_BYTES, RequestSizeLimitMiddleware, app

client = TestClient(app)


def upload(name, data):
    return client.post("/api/analyze/file", files={"file": (name, data)})


def test_docx_extraction():
    doc = Document()
    doc.add_paragraph("Wonderful product works perfectly.")
    output = BytesIO()
    doc.save(output)
    response = upload("notes.docx", output.getvalue())
    assert response.status_code == 200, response.text
    assert response.json()["stats"]["words"] >= 4
    assert "Wonderful" in response.json()["source"]["text"]


def test_xlsx_extraction():
    book = Workbook()
    sheet = book.active
    sheet.title = "Feedback"
    sheet.append(["great", "service"])
    sheet.append(["excellent", "quality"])
    output = BytesIO()
    book.save(output)
    response = upload("feedback.xlsx", output.getvalue())
    assert response.status_code == 200, response.text
    assert response.json()["stats"]["words"] >= 4


def test_pptx_extraction():
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = "Excellent results"
    slide.placeholders[1].text = "The project works wonderfully."
    output = BytesIO()
    deck.save(output)
    response = upload("slides.pptx", output.getvalue())
    assert response.status_code == 200, response.text
    assert response.json()["stats"]["words"] >= 5


def test_office_wrong_signature_rejected():
    response = upload("fake.docx", b"not a zip archive")
    assert response.status_code == 400
    assert "signature" in response.json()["detail"]


def test_upload_above_7mb_rejected():
    response = upload("large.txt", b"a" * (7 * 1024 * 1024 + 1))
    assert response.status_code in (400, 413)


def test_boolean_not_accepted_as_integer_parameter():
    response = client.post("/api/analyze", json={"text": "Some words here", "top_n": True})
    assert response.status_code == 422


def test_legacy_office_binary_types_rejected():
    response = upload("legacy.doc", b"\xd0\xcf\x11\xe0binary")
    assert response.status_code == 400


def test_pdf_signature_checked():
    response = upload("fake.pdf", b"not a pdf")
    assert response.status_code == 400
    assert "signature" in response.json()["detail"]


def test_compressed_archive_bomb_rejected():
    archive = BytesIO()
    with ZipFile(archive, "w", ZIP_DEFLATED) as zipped:
        zipped.writestr("[Content_Types].xml", "x" * 1_000_000)
        zipped.writestr("word/document.xml", "x")
    response = upload("bomb.docx", archive.getvalue())
    assert response.status_code == 400
    assert "compression ratio" in response.json()["detail"]


def test_docx_preserves_body_order_headers_footers_and_merged_cells():
    doc = Document()
    doc.sections[0].header.paragraphs[0].text = "header_marker"
    doc.sections[0].footer.paragraphs[0].text = "footer_marker"
    doc.add_paragraph("before_marker")
    table = doc.add_table(rows=1, cols=2)
    merged = table.cell(0, 0).merge(table.cell(0, 1))
    merged.text = "merged_marker"
    nested = merged.add_table(rows=1, cols=1)
    nested.cell(0, 0).text = "nested_marker"
    doc.add_paragraph("after_marker")
    output = BytesIO()
    doc.save(output)

    response = upload("ordered.docx", output.getvalue())
    assert response.status_code == 200, response.text
    text = response.json()["source"]["text"]
    assert text.index("before_marker") < text.index("merged_marker") < text.index("after_marker")
    assert "header_marker" in text and "footer_marker" in text and "nested_marker" in text
    assert text.count("merged_marker") == 1


def test_pptx_extracts_grouped_shape_text():
    from pptx.util import Inches

    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    group = slide.shapes.add_group_shape()
    shape = group.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1))
    shape.text_frame.text = "grouped_shape_marker"
    output = BytesIO()
    deck.save(output)
    response = upload("grouped.pptx", output.getvalue())
    assert response.status_code == 200, response.text
    assert "grouped_shape_marker" in response.json()["source"]["text"]


def test_xlsx_ignores_inflated_sheet_dimension():
    source = BytesIO()
    book = Workbook()
    book.active["A1"] = "visible_marker"
    book.active["B2"] = "second_marker"
    book.active["XFD1048576"] = "stray_cell_marker"
    book.save(source)
    rewritten = BytesIO()
    with ZipFile(source) as original, ZipFile(rewritten, "w", ZIP_DEFLATED) as changed:
        for info in original.infolist():
            content = original.read(info.filename)
            if info.filename == "xl/worksheets/sheet1.xml":
                xml = content.decode("utf-8")
                xml, n = re.subn(r'<dimension ref="[^"]+"\s*/>',
                                 '<dimension ref="A1:XFD1048576"/>', xml, count=1)
                assert n == 1
                content = xml.encode("utf-8")
            changed.writestr(info.filename, content)
    response = upload("stray-dimension.xlsx", rewritten.getvalue())
    assert response.status_code == 200, response.text
    assert "visible_marker" in response.json()["source"]["text"]
    assert "stray_cell_marker" in response.json()["source"]["text"]


def test_xlsx_omits_hidden_sheets():
    book = Workbook()
    book.active["A1"] = "public_marker"
    hidden = book.create_sheet("HiddenSecrets")
    hidden["A1"] = "hidden_marker"
    hidden.sheet_state = "hidden"
    output = BytesIO()
    book.save(output)
    response = upload("hidden.xlsx", output.getvalue())
    assert response.status_code == 200, response.text
    text = response.json()["source"]["text"]
    assert "public_marker" in text and "hidden_marker" not in text and "HiddenSecrets" not in text


def test_bomless_utf16_le_and_be():
    for encoding in ("utf-16-le", "utf-16-be"):
        response = upload(f"{encoding}.txt", "Readable words here.".encode(encoding))
        assert response.status_code == 200, response.text
        assert "Readable words here." in response.json()["source"]["text"]


def test_missing_file_returns_clear_400():
    response = client.post("/api/analyze/file")
    assert response.status_code == 400
    assert response.json()["detail"] == "No file was uploaded."


def test_chunked_oversized_request_returns_413():
    messages = [
        {"type": "http.request", "body": b"x" * (MAX_REQUEST_BYTES // 2), "more_body": True},
        {"type": "http.request", "body": b"x" * (MAX_REQUEST_BYTES // 2 + 1), "more_body": True},
    ]
    sent = []

    async def receive():
        return messages.pop(0) if messages else {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    async def downstream(scope, receive, send):
        while True:
            event = await receive()
            if event["type"] == "http.disconnect" or not event.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 400, "headers": []})
        await send({"type": "http.response.body", "body": b"bad multipart"})

    asyncio.run(RequestSizeLimitMiddleware(downstream)(
        {"type": "http", "headers": [(b"content-type", b"multipart/form-data; boundary=test")]},
        receive, send,
    ))
    assert sent[0]["status"] == 413
    assert b"7 MB limit" in sent[1]["body"]
