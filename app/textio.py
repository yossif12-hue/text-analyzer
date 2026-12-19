"""Bounded decoding and extraction for uploaded documents."""
from __future__ import annotations

import io
import os
import re
import zipfile
from pathlib import PurePosixPath

MAX_FILE_BYTES = 7 * 1024 * 1024
MAX_EXTRACTED_CHARS = 10_000_000
MAX_ARCHIVE_ENTRIES = 2_000
MAX_ARCHIVE_UNCOMPRESSED = 64 * 1024 * 1024
MAX_ARCHIVE_RATIO = 200
MAX_PDF_PAGES = 1_000
MAX_SPREADSHEET_CELLS = 500_000

ALLOWED_EXTENSIONS = {
    ".txt", ".md", ".csv", ".log", ".text", ".json", ".srt",
    ".pdf", ".docx", ".xlsx", ".pptx",
}
_ARABIC = re.compile(r"[\u0600-\u06FF]")


def check_extension(filename: str) -> None:
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = " ".join(sorted(ALLOWED_EXTENSIONS))
        raise ValueError(f"Unsupported file type. Allowed types: {allowed}")


def _bounded_join(chunks) -> str:
    out = []
    total = 0
    for chunk in chunks:
        if chunk is None:
            continue
        s = str(chunk)
        total += len(s) + (1 if out else 0)
        if total > MAX_EXTRACTED_CHARS:
            raise ValueError(f"Extracted text is too long (maximum {MAX_EXTRACTED_CHARS:,} characters).")
        out.append(s)
    text = "\n".join(out)
    if not text.strip():
        raise ValueError("No readable text was found in the file.")
    return text


def _validate_zip(data: bytes) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        entries = archive.infolist()
    except (zipfile.BadZipFile, OSError, ValueError):
        raise ValueError("The document archive is invalid or corrupted.")
    if len(entries) > MAX_ARCHIVE_ENTRIES:
        archive.close()
        raise ValueError("The document contains too many embedded items.")
    total = 0
    for entry in entries:
        path = PurePosixPath(entry.filename)
        if path.is_absolute() or ".." in path.parts or entry.flag_bits & 1:
            archive.close()
            raise ValueError("The document contains an unsafe or encrypted archive entry.")
        total += entry.file_size
        if total > MAX_ARCHIVE_UNCOMPRESSED:
            archive.close()
            raise ValueError("The document expands beyond the safe extraction limit.")
        if entry.file_size and entry.compress_size == 0:
            archive.close()
            raise ValueError("The document contains an invalid compressed item.")
        if entry.compress_size and entry.file_size / entry.compress_size > MAX_ARCHIVE_RATIO:
            archive.close()
            raise ValueError("The document compression ratio exceeds the safe limit.")
    return archive


def _docx_blocks(container, element):
    """Yield paragraphs and tables in document order for body/cells/headers."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for child in element.iterchildren():
        if child.tag.endswith("}p"):
            yield Paragraph(child, container)
        elif child.tag.endswith("}tbl"):
            yield Table(child, container)


def _docx_table_text(table, seen_cells: set) -> list[str]:
    chunks = []
    for row in table.rows:
        values = []
        for cell in row.cells:
            tc = cell._tc
            if tc in seen_cells:  # merged cells appear more than once via row.cells
                continue
            seen_cells.add(tc)
            cell_chunks = _docx_container_text(cell, tc, seen_cells)
            if cell_chunks:
                values.append(" ".join(cell_chunks))
        if values:
            chunks.append("\t".join(values))
    return chunks


def _docx_container_text(container, element, seen_cells: set) -> list[str]:
    chunks = []
    for block in _docx_blocks(container, element):
        if hasattr(block, "text") and block.__class__.__name__ == "Paragraph":
            if block.text.strip():
                chunks.append(block.text)
        else:
            chunks.extend(_docx_table_text(block, seen_cells))
    return chunks


def _xlsx_actual_rows(ws, wb):
    """Stream only real XML rows, ignoring bogus worksheet dimension padding."""
    from openpyxl.worksheet._reader import WorkSheetParser

    source = ws._get_source()
    try:
        parser = WorkSheetParser(
            source, wb.shared_strings, data_only=True, epoch=wb.epoch,
            date_formats=wb._date_formats, timedelta_formats=wb._timedelta_formats,
        )
        yield from parser.parse()
    finally:
        source.close()


def _extract_office(data: bytes, ext: str) -> str:
    archive = _validate_zip(data)
    try:
        names = set(archive.namelist())
        required = {
            ".docx": "word/document.xml",
            ".xlsx": "xl/workbook.xml",
            ".pptx": "ppt/presentation.xml",
        }[ext]
        if required not in names or "[Content_Types].xml" not in names:
            raise ValueError("The file does not appear to be a valid Office Open XML document.")
        archive.close()
        if ext == ".docx":
            from docx import Document
            doc = Document(io.BytesIO(data))
            seen_cells = set()
            chunks = _docx_container_text(doc, doc.element.body, seen_cells)
            seen_parts = set()
            for section in doc.sections:
                for part in (section.header, section.footer):
                    part_name = str(part.part.partname)
                    if part_name in seen_parts:
                        continue
                    seen_parts.add(part_name)
                    chunks.extend(_docx_container_text(part, part._element, seen_cells))
            return _bounded_join(chunks)
        if ext == ".xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            chunks = []
            cells = 0
            extracted_chars = 0
            try:
                for ws in wb.worksheets:
                    if ws.sheet_state != "visible":
                        continue
                    chunks.append(ws.title)
                    extracted_chars += len(ws.title) + 1
                    for _row_number, row in _xlsx_actual_rows(ws, wb):
                        nonempty = [cell for cell in row if cell.get("value") not in (None, "")]
                        cells += len(nonempty)
                        if cells > MAX_SPREADSHEET_CELLS:
                            raise ValueError("The spreadsheet contains too many cells to analyze safely.")
                        row_text = "\t".join(str(cell["value"]) for cell in nonempty)
                        chunks.append(row_text)
                        extracted_chars += len(row_text) + 1
                        if extracted_chars > MAX_EXTRACTED_CHARS:
                            raise ValueError(f"Extracted text is too long (maximum {MAX_EXTRACTED_CHARS:,} characters).")
            finally:
                wb.close()
            return _bounded_join(chunks)
        from pptx import Presentation
        presentation = Presentation(io.BytesIO(data))
        chunks = []

        def visit_shapes(shapes):
            for shape in shapes:
                if getattr(shape, "shape_type", None) == 6 and hasattr(shape, "shapes"):
                    visit_shapes(shape.shapes)
                    continue
                if getattr(shape, "has_text_frame", False) and shape.text.strip():
                    chunks.append(shape.text)
                if getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        chunks.append("\t".join(cell.text for cell in row.cells))

        for slide in presentation.slides:
            visit_shapes(slide.shapes)
        return _bounded_join(chunks)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Could not safely read this Office document. It may be damaged or unsupported.") from exc


def decode_bytes(data: bytes, filename: str = "") -> str:
    if not data:
        raise ValueError("The file is empty.")
    ext = os.path.splitext(filename or "")[1].lower()
    if ext in {".docx", ".xlsx", ".pptx"}:
        if not data.startswith(b"PK\x03\x04"):
            raise ValueError("The file signature does not match an Office Open XML document.")
        return _extract_office(data, ext)
    if ext == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise ValueError("The file signature does not match a PDF document.")
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data), strict=True)
            if reader.is_encrypted:
                raise ValueError("Password-protected PDFs are not supported.")
            if len(reader.pages) > MAX_PDF_PAGES:
                raise ValueError(f"The PDF exceeds the {MAX_PDF_PAGES}-page safety limit.")
            chunks = []
            extracted_chars = 0
            for page in reader.pages:
                page_text = page.extract_text() or ""
                chunks.append(page_text)
                extracted_chars += len(page_text) + 1
                if extracted_chars > MAX_EXTRACTED_CHARS:
                    raise ValueError(f"Extracted text is too long (maximum {MAX_EXTRACTED_CHARS:,} characters).")
            return _bounded_join(chunks)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("Could not safely read this PDF. It may be damaged or contain unsupported content.") from exc
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise ValueError("Could not read the file (invalid UTF-16 encoding).") from exc
    if b"\x00" in data:
        if len(data) >= 4:
            even, odd = data[0::2], data[1::2]
            even_ratio = even.count(0) / len(even) if even else 0
            odd_ratio = odd.count(0) / len(odd) if odd else 0
            try:
                if odd_ratio > 0.3 and even_ratio < 0.1:
                    text = data.decode("utf-16-le")
                elif even_ratio > 0.3 and odd_ratio < 0.1:
                    text = data.decode("utf-16-be")
                else:
                    raise ValueError("This is not a text file.")
            except UnicodeDecodeError as exc:
                raise ValueError("Could not read the file (invalid UTF-16 encoding).") from exc
            if len(text) > MAX_EXTRACTED_CHARS:
                raise ValueError(f"Extracted text is too long (maximum {MAX_EXTRACTED_CHARS:,} characters).")
            return text
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        arabic_try = data.decode("cp1256", errors="replace")
        letters = [c for c in arabic_try if c.isalpha()]
        if letters and len(_ARABIC.findall(arabic_try)) / len(letters) > 0.3:
            text = arabic_try
        else:
            text = data.decode("cp1252", errors="replace")
    if len(text) > MAX_EXTRACTED_CHARS:
        raise ValueError(f"Extracted text is too long (maximum {MAX_EXTRACTED_CHARS:,} characters).")
    if not text.strip():
        raise ValueError("No readable text was found in the file.")
    return text
