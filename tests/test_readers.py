"""Exercise PDF/text boundaries using generated documents, without OCR downloads."""

import hashlib
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

import syllabus_calendar
from scripts.verify_samples import ExpectedSource, inspect_source


def write_pdf(path: Path, pages: list[str | None]) -> None:
    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(width=612, height=792)
        if text is not None:
            font = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            })
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
            })
            stream = DecodedStreamObject()
            escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            stream.set_data(f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("ascii"))
            page[NameObject("/Contents")] = stream
    writer.write(path)
    writer.close()


def test_pdf_text_layer_does_not_invoke_ocr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "ordinary.pdf"
    write_pdf(source, ["Final exam December 15, 2026"])

    def unexpected_ocr(**kwargs: object) -> None:
        pytest.fail("A readable text page must not initialize OCR")

    monkeypatch.setattr(syllabus_calendar, "RapidOCR", unexpected_ocr)
    pages = syllabus_calendar.read_file(source)
    assert len(pages) == 1 and pages[0]["ocr"] is False
    assert "December 15, 2026" in pages[0]["text"]


@pytest.mark.parametrize("ocr_text", ["Assignment due November 19, 2026", ""])
def test_mixed_pdf_marks_only_the_ocr_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ocr_text: str,
) -> None:
    source = tmp_path / "mixed.pdf"
    write_pdf(source, ["Final exam December 15, 2026", None])
    calls: list[str] = []
    monkeypatch.setattr(syllabus_calendar, "RapidOCR", lambda **kwargs: object())

    def fake_ocr(page: pdfium.PdfPage, engine: object) -> str:
        calls.append("ocr")
        page.close()
        return ocr_text

    monkeypatch.setattr(syllabus_calendar, "read_ocr_page", fake_ocr)
    pages = syllabus_calendar.read_file(source)
    assert [p["ocr"] for p in pages] == [False, True]
    assert pages[1]["text"] == ocr_text
    assert calls == ["ocr"]


def test_unreadable_pdf_is_not_a_successful_empty_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "unreadable.pdf"
    write_pdf(source, [None])
    monkeypatch.setattr(syllabus_calendar, "RapidOCR", lambda **kwargs: object())

    def empty_ocr(page: pdfium.PdfPage, engine: object) -> str:
        page.close()
        return ""

    monkeypatch.setattr(syllabus_calendar, "read_ocr_page", empty_ocr)
    with pytest.raises(ValueError, match="No readable text"):
        syllabus_calendar.read_file(source)


def test_text_bom_and_page_boundaries(tmp_path: Path) -> None:
    source = tmp_path / "announcement.txt"
    source.write_text("First page\fSecond page", encoding="utf-8-sig")
    assert syllabus_calendar.read_file(source) == [
        {"text": "First page", "ocr": False}, {"text": "Second page", "ocr": False},
    ]


def test_unsupported_file_type_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="PDF or UTF-8"):
        syllabus_calendar.read_file(tmp_path / "calendar.exe")


def test_source_verifier_detects_content_and_reader_changes(tmp_path: Path) -> None:
    source = tmp_path / "sample.pdf"
    write_pdf(source, ["Exam November 19, 2026", None])
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    assert inspect_source(source, ExpectedSource(source.name, digest, ("text", "ocr"))) == []
    assert inspect_source(source, ExpectedSource(source.name, digest, ("text", "text")))
    assert inspect_source(source, ExpectedSource(source.name, "0" * 64, ("text", "ocr")))
