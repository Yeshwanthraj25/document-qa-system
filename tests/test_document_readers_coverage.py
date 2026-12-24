from io import BytesIO
from types import SimpleNamespace

import pytest
from pypdf import PdfWriter

from src.utils import document_loader, pdf_reader
from src.utils.exceptions.custom_exceptions import InvalidDocumentError


def test_text_and_markdown_loading():
    assert document_loader.load_document("notes.MD", b"\xef\xbb\xbfhello\r\nworld") == [(1, "hello\nworld")]
    for name, data in [("notes.txt", b"  "), ("notes.txt", b"\xff"), ("notes.csv", b"a,b"), (None, b"hello")]:
        with pytest.raises(InvalidDocumentError):
            document_loader.load_document(name, data)


def test_pdf_errors():
    with pytest.raises(InvalidDocumentError):
        pdf_reader.read_pdf(b"not a pdf")
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    data = BytesIO()
    writer.write(data)
    with pytest.raises(InvalidDocumentError):
        pdf_reader.read_pdf(data.getvalue())
    writer.encrypt("password")
    data = BytesIO()
    writer.write(data)
    with pytest.raises(InvalidDocumentError):
        pdf_reader.read_pdf(data.getvalue())


def test_pdf_extracts_nonempty_pages(monkeypatch):
    reader = SimpleNamespace(is_encrypted=False, pages=[SimpleNamespace(extract_text=lambda: "  "), SimpleNamespace(extract_text=lambda: "hello")])
    monkeypatch.setattr(pdf_reader, "PdfReader", lambda stream: reader)
    assert pdf_reader.read_pdf(b"pdf") == [(2, "hello")]
