"""Run the real PDFium + RapidOCR + ONNX path once; other reader tests stub OCR."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from syllabus_app import sources
from syllabus_app.application import import_file
from syllabus_app.domain import Course
from syllabus_app.store import Store


def image_only_pdf(path: Path, text: str) -> None:
    with Image.new("RGB", (1600, 450), "white") as scan:
        ImageDraw.Draw(scan).text((70, 100), text, fill="black", font=ImageFont.load_default(size=44))
        scan.save(path, "PDF", resolution=150)


def test_image_only_pdf_is_read_by_the_real_ocr_engine(tmp_path: Path) -> None:
    source = tmp_path / "scanned syllabus.pdf"
    image_only_pdf(source, "Final exam December 15, 2026 at 15:00.")
    pages = sources.read_file(source)
    assert len(pages) == 1 and pages[0].ocr
    text = " ".join(pages[0].text.split()).lower()
    assert "final exam" in text and "2026" in text and "15:00" in text


def test_ocr_text_reaches_review_as_an_exam_proposal(tmp_path: Path) -> None:
    source = tmp_path / "scanned syllabus.pdf"
    image_only_pdf(source, "Final exam December 15, 2026 at 15:00.")
    store = Store(tmp_path / "work.sqlite3")
    try:
        course = Course.create("OCR 101", "Fall", 2026, "America/New_York")
        store.add_course(course)
        imported = import_file(store, course, source)
        assert imported.page_ocr == (True,)
        proposals = store.candidates(course.id)
        assert [(item.kind, item.day, item.start) for item in proposals] == [("exam", "2026-12-15", "15:00")]
    finally:
        store.close()

