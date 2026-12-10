"""PDF/text reading boundaries: generated documents, a fake OCR engine, and a few real OCR scans."""

import hashlib
import random
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pypdf import PdfReader, PdfWriter
from pypdf.errors import LimitReachedError
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from syllabus_app import sources
from syllabus_app.application import import_file
from syllabus_app.domain import Course, Page
from syllabus_app.store import Store
from scripts.verify_samples import ExpectedSource, inspect_source


def write_pdf(path: Path, pages: list[str | None]) -> None:
    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(width=612, height=792)
        if text is not None:
            font = DictionaryObject(
                {
                    NameObject("/Type"): NameObject("/Font"),
                    NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                }
            )
            page[NameObject("/Resources")] = DictionaryObject(
                {
                    NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
                }
            )
            stream = DecodedStreamObject()
            escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            stream.set_data(f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("ascii"))
            page[NameObject("/Contents")] = stream
    writer.write(path)
    writer.close()


def text_image(lines: list[str], size: tuple[int, int] = (900, 360)) -> Image.Image:
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=30)
    for number, line in enumerate(lines):
        draw.text((30, 30 + number * 60), line, fill="black", font=font)
    return image


def write_scan(path: Path, image: Image.Image, footer: str | None = None, rotate: int = 0) -> None:
    """A PDF page that is one image (a scan), optionally with a tiny text-layer footer."""
    image.save(path, "PDF", resolution=100)
    if footer is None and not rotate:
        return
    reader = PdfReader(path)
    writer = PdfWriter()
    page = writer.add_page(reader.pages[0])
    if rotate:
        page.rotate(rotate)
    writer.write(path)
    writer.close()
    if footer:
        stamp = path.with_suffix(".stamp.pdf")
        write_pdf(stamp, [footer])
        base = PdfWriter(clone_from=path)
        base.pages[0].merge_page(PdfReader(stamp).pages[0])
        base.write(path)
        base.close()


class FakeEngine:
    """Stands in for RapidOCR: returns queued results and records how it was called."""

    def __init__(self, *results: object) -> None:
        self.results, self.calls = list(results), []

    def __call__(self, image: object, use_cls: bool = True) -> object:
        self.calls.append(use_cls)
        return self.results.pop(0) if len(self.results) > 1 else self.results[0]


def ocr_result(*lines: str, scores: tuple[float, ...] | None = None, x: float = 10, tall: bool = False) -> object:
    boxes = []
    for number, line in enumerate(lines):
        width, height = (20.0, 20.0 * len(line)) if tall else (20.0 * len(line), 20.0)
        top = 50.0 + number * 60
        left = x + (number * 200 if tall else 0)
        boxes.append([(left, top), (left + width, top), (left + width, top + height), (left, top + height)])
    return SimpleNamespace(txts=tuple(lines), boxes=boxes, scores=scores or (0.99,) * len(lines))


def use_engine(monkeypatch: pytest.MonkeyPatch, *results: object) -> FakeEngine:
    engine = FakeEngine(*results)
    monkeypatch.setattr(sources, "make_engine", lambda: engine)
    return engine


def inked_page(path: Path) -> None:
    """A page with ink but no text layer, so the reader must route it to OCR."""
    write_scan(path, text_image(["Quiz 1 due October 5, 2026"]))


def test_pdf_text_layer_does_not_invoke_ocr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "ordinary.pdf"
    write_pdf(source, ["Final exam December 15, 2026 and enough other text to be clearly a real text layer page"])

    def unexpected_ocr() -> None:
        pytest.fail("A readable text page must not initialize OCR")

    monkeypatch.setattr(sources, "make_engine", unexpected_ocr)
    pages = sources.read_file(source)
    assert len(pages) == 1 and pages[0].ocr is False
    assert "December 15, 2026" in pages[0].text


def test_importing_the_application_does_not_load_the_ocr_stack() -> None:
    import subprocess
    import sys

    code = "import sys, syllabus_app.application; sys.exit('rapidocr' in sys.modules or 'onnxruntime' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_mixed_pdf_marks_only_the_ocr_page(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    text_pdf, scan_pdf, source = tmp_path / "t.pdf", tmp_path / "s.pdf", tmp_path / "mixed.pdf"
    write_pdf(text_pdf, ["Final exam December 15, 2026 and enough other text to be clearly a real text layer page"])
    inked_page(scan_pdf)
    writer = PdfWriter()
    for part in (text_pdf, scan_pdf):
        writer.append(part)
    writer.write(source)
    engine = use_engine(monkeypatch, ocr_result("Assignment due November 19, 2026"))
    pages = sources.read_file(source)
    assert [p.ocr for p in pages] == [False, True]
    assert "Assignment due November 19, 2026" in pages[1].text
    assert len(engine.calls) == 1


def test_unreadable_pdf_is_not_a_successful_empty_import(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "unreadable.pdf"
    write_pdf(source, [None])
    use_engine(monkeypatch, ocr_result())
    with pytest.raises(ValueError, match="No readable text"):
        sources.read_file(source)


def test_blank_scan_pages_are_not_sent_to_ocr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "blank-back.pdf"
    write_pdf(source, [None, "Final exam December 15, 2026 and enough other text to be a real text layer page"])
    engine = use_engine(monkeypatch, ocr_result("must not be read"))
    pages = sources.read_file(source)
    assert engine.calls == [] and pages[0].text == ""


def test_hybrid_scan_with_a_tiny_footer_is_ocred_and_merged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "hybrid.pdf"
    write_scan(source, text_image(["Quiz 1 due October 5, 2026"]), footer="Scanned with CamScanner - page 1 of 1")
    assert "CamScanner" in (PdfReader(source).pages[0].extract_text() or "")
    use_engine(monkeypatch, ocr_result("Quiz 1 due October 5, 2026"))
    [page] = sources.read_file(source)
    assert page.ocr and "Quiz 1 due October 5, 2026" in page.text and "CamScanner" in page.text


def test_short_text_page_without_a_big_image_is_not_ocred(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "short.pdf"
    write_pdf(source, ["Page 3 of 9"])

    def unexpected_ocr() -> None:
        pytest.fail("A short text page without an image is not a scan")

    monkeypatch.setattr(sources, "make_engine", unexpected_ocr)
    assert sources.read_file(source) == [Page("Page 3 of 9")]


def test_sideways_scan_is_retried_at_ninety_degrees_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "sideways.pdf"
    inked_page(source)
    sideways = ocr_result("Quiz 1 due October 5, 2026", "Final exam December 15, 2026", tall=True)
    upright = ocr_result("Quiz 1 due October 5, 2026", "Final exam December 15, 2026")
    engine = use_engine(monkeypatch, sideways, upright)
    [page] = sources.read_file(source)
    assert page.text.splitlines()[0].startswith("Quiz 1") and "sideways" in " ".join(page.notes)
    assert engine.calls[0] is True and engine.calls[1] is False  # the retry skips the 180-degree classifier


def test_page_that_stays_unreadable_asks_the_user_to_rotate_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "hopeless.pdf"
    inked_page(source)
    use_engine(monkeypatch, ocr_result())
    with pytest.raises(ValueError, match="rotating the file"):
        sources.read_file(source)


def test_low_confidence_boxes_are_recorded_and_announced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "blurred.pdf"
    inked_page(source)
    result = ocr_result(
        "Homework due November 19, 2026", "Quiz due Oct 5", "Exam on Dec 15, 2026", scores=(0.99, 0.72, 0.97)
    )
    use_engine(monkeypatch, result)
    [page] = sources.read_file(source)
    assert page.uncertain == ("Quiz due Oct 5",)
    assert any("low-confidence" in note for note in page.notes)


def test_many_garbled_boxes_trigger_a_warning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "garbled.pdf"
    inked_page(source)
    junk = ("Toe", "r", "n", "nn", "o", "s", "Quiz due", "s r")
    use_engine(monkeypatch, ocr_result(*junk, scores=(0.4,) * len(junk)))
    [page] = sources.read_file(source)
    assert any("garbled" in note for note in page.notes)


def test_low_yield_page_is_retried_and_the_better_read_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "blur.pdf"
    write_scan(
        source, text_image(["Quiz 1 due October 5, 2026", "Midterm exam Oct 20, 2026", "Final exam Dec 15, 2026"])
    )
    one_line = ocr_result("Quiz 1 due October 5, 2026")
    three = ocr_result("Quiz 1 due October 5, 2026", "Midterm exam Oct 20, 2026", "Final exam Dec 15, 2026")
    engine = use_engine(monkeypatch, one_line, three)
    [page] = sources.read_file(source)
    assert len(engine.calls) == 2 and len(page.text.splitlines()) == 3


def test_ocr_layout_keeps_indent_and_separates_cells_without_wide_gutters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "table.pdf"
    inked_page(source)
    boxes = [
        [(10, 50), (60, 50), (60, 70), (10, 70)],
        [(100, 50), (300, 50), (300, 70), (100, 70)],
        [(400, 50), (520, 50), (520, 70), (400, 70)],
        [(100, 110), (260, 110), (260, 130), (100, 130)],
    ]
    result = SimpleNamespace(txts=("1", "2026-09-03", "First class", "and the shell"), boxes=boxes, scores=(0.99,) * 4)
    use_engine(monkeypatch, result)
    [page] = sources.read_file(source)
    first, second = page.text.splitlines()
    assert first == "1  2026-09-03  First class"  # cells stay two spaces apart, never a wide gutter
    assert second.strip() == "and the shell" and len(second) - len(second.lstrip()) > 0  # indent shows it is wrapped


def test_ocr_engine_failure_on_one_page_skips_it_with_a_note(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    text_pdf, scan_pdf, source = tmp_path / "t.pdf", tmp_path / "s.pdf", tmp_path / "both.pdf"
    write_pdf(text_pdf, ["Final exam December 15, 2026 and enough other text to be clearly a real text layer page"])
    inked_page(scan_pdf)
    writer = PdfWriter()
    for part in (text_pdf, scan_pdf):
        writer.append(part)
    writer.write(source)

    class Broken:
        def __call__(self, image: object, use_cls: bool = True) -> object:
            raise RuntimeError("onnx exploded")

    monkeypatch.setattr(sources, "make_engine", lambda: Broken())
    pages = sources.read_file(source)
    assert "December 15" in pages[0].text and pages[1].text == ""
    assert "Page 2" in pages[1].notes[0] and "OCR failed" in pages[1].notes[0]


def test_ocr_unavailable_is_an_actionable_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "scan.pdf"
    inked_page(source)

    def missing() -> None:
        raise ValueError("Local OCR is not available (ImportError). Use a PDF with a text layer")

    monkeypatch.setattr(sources, "make_engine", missing)
    with pytest.raises(ValueError, match="Local OCR is not available"):
        sources.read_file(source)


def test_too_many_scanned_pages_are_refused_up_front(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "long.pdf"
    write_scan(source, text_image(["Quiz"]))
    monkeypatch.setattr(sources, "MAX_OCR_PAGES", 0)

    def unexpected_ocr() -> None:
        pytest.fail("The page limit must be checked before OCR starts")

    monkeypatch.setattr(sources, "make_engine", unexpected_ocr)
    with pytest.raises(ValueError, match="limit"):
        sources.read_file(source)


# ---- real OCR (RapidOCR models ship with the package; images are small to keep this quick) ----------


@pytest.fixture(scope="module")
def real_engine():
    return sources.make_engine()


@pytest.fixture
def real_ocr(real_engine, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(sources, "make_engine", lambda: real_engine)


def test_real_ocr_reads_a_scan_and_its_hybrid_footer(tmp_path: Path, real_ocr) -> None:
    source = tmp_path / "hybrid.pdf"
    write_scan(
        source,
        text_image(["Quiz 1 due October 5, 2026", "Lecture: TR 2:00-3:15 pm"]),
        footer="Scanned with CamScanner - page 1 of 1",
    )
    [page] = sources.read_file(source)
    assert page.ocr and "Quiz 1 due October 5, 2026" in page.text
    assert "2:00-3:15" in page.text and "CamScanner" in page.text


def test_real_ocr_reads_a_sideways_scan(tmp_path: Path, real_ocr) -> None:
    source = tmp_path / "sideways.pdf"
    upright = text_image(["Quiz 1 due October 5, 2026", "Midterm exam: Oct 20, 2026", "Lecture: TR 2:00-3:15 pm"])
    write_scan(source, upright.rotate(90, expand=True))
    [page] = sources.read_file(source)
    lines = page.text.splitlines()
    assert lines[0].startswith("Quiz 1 due October 5, 2026") and lines[-1].startswith("Lecture: TR")
    assert any("sideways" in note for note in page.notes)


def test_real_ocr_reads_all_three_lines_of_a_blurred_scan(tmp_path: Path, real_ocr) -> None:
    source = tmp_path / "blur.pdf"
    image = text_image(["Quiz 1 due October 5, 2026", "Midterm exam: Oct 20, 2026", "Final exam: Dec 15, 2026"])
    write_scan(source, image.filter(ImageFilter.GaussianBlur(3.0)))
    [page] = sources.read_file(source)
    assert "Oct 20, 2026" in page.text and "Dec 15, 2026" in page.text


# ---- text files -----------------------------------------------------------------------------------------


def test_text_bom_and_page_boundaries(tmp_path: Path) -> None:
    source = tmp_path / "announcement.txt"
    source.write_text("First page\fSecond page", encoding="utf-8-sig")
    assert sources.read_file(source) == [Page("First page"), Page("Second page")]


@pytest.mark.parametrize("suffix", [".txt", ".md", ".markdown", ".text", ".TXT"])
def test_text_extensions_are_accepted(tmp_path: Path, suffix: str) -> None:
    source = tmp_path / f"notes{suffix}"
    source.write_text("Quiz due Oct 5, 2026", encoding="utf-8")
    assert sources.read_file(source) == [Page("Quiz due Oct 5, 2026")]


def test_line_endings_are_normalised(tmp_path: Path) -> None:
    source = tmp_path / "old-mac.txt"
    source.write_bytes(b"Lecture: TR 2:00-3:15 pm\rExam Dec 15, 2026\r\nQuiz\n")
    assert sources.read_file(source)[0].text == "Lecture: TR 2:00-3:15 pm\nExam Dec 15, 2026\nQuiz\n"


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "utf-16-be", "utf-32"])
def test_utf16_and_utf32_text_is_decoded(tmp_path: Path, encoding: str) -> None:
    source = tmp_path / "wide.txt"
    text = "Course DEMO 101\nAssignment due November 19, 2026\nLecture: TR 2:00-3:15 pm"
    data = text.encode(encoding)
    if encoding in {"utf-16-le", "utf-16-be"}:
        assert not data.startswith((b"\xff\xfe", b"\xfe\xff"))  # no byte order mark at all
    else:
        assert data.startswith((b"\xff\xfe", b"\xfe\xff"))
    source.write_bytes(data)
    assert sources.read_file(source) == [Page(text)]


@pytest.mark.parametrize(
    "encoding,text", [("latin-1", "Caf\xe9 quiz due Oct 5, 2026"), ("cp1252", "Quiz “due” Oct 5, 2026")]
)
def test_non_utf8_text_asks_for_a_utf8_copy(tmp_path: Path, encoding: str, text: str) -> None:
    source = tmp_path / "old.txt"
    source.write_bytes(text.encode(encoding))
    with pytest.raises(ValueError, match="UTF-8"):
        sources.read_file(source)


def test_binary_and_disguised_files_get_specific_messages(tmp_path: Path) -> None:
    binary = tmp_path / "random.txt"
    binary.write_bytes(bytes(random.Random(5).randrange(256) for _ in range(2000)))
    with pytest.raises(ValueError, match="UTF-8|binary"):
        sources.read_file(binary)
    pdf_as_text = tmp_path / "actually-a-pdf.txt"
    write_pdf(pdf_as_text, ["Quiz"])
    with pytest.raises(ValueError, match="Rename it to end in .pdf"):
        sources.read_file(pdf_as_text)


def test_stray_nul_byte_does_not_split_a_word(tmp_path: Path) -> None:
    source = tmp_path / "nul.txt"
    source.write_bytes(b"Assignment Al\x00pha due November 19, 2026")
    assert sources.read_file(source)[0].text == "Assignment Alpha due November 19, 2026"


@pytest.mark.parametrize("content", [b"", b"  \n\t \n"])
def test_empty_text_is_not_a_successful_import(tmp_path: Path, content: bytes) -> None:
    source = tmp_path / "empty.txt"
    source.write_bytes(content)
    with pytest.raises(ValueError, match="No readable text"):
        sources.read_file(source)


def test_very_large_text_is_refused_with_advice(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sources, "MAX_TEXT_BYTES", 100)
    source = tmp_path / "huge.txt"
    source.write_text("Quiz due Oct 5, 2026\n" * 20, encoding="utf-8")
    with pytest.raises(ValueError, match="limited to"):
        sources.read_file(source)


@pytest.mark.parametrize("name", ["calendar.exe", "syllabus.docx", "notes"])
def test_unsupported_file_type_is_rejected(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError, match="PDF or UTF-8"):
        sources.read_file(tmp_path / name)


# ---- damaged, protected and hostile PDFs ----------------------------------------------------------------


def test_zero_byte_and_fake_and_truncated_pdfs_have_distinct_messages(tmp_path: Path) -> None:
    zero = tmp_path / "zero.pdf"
    zero.write_bytes(b"")
    with pytest.raises(ValueError, match=r"empty \(0 bytes\)"):
        sources.read_file(zero)
    fake = tmp_path / "fake.pdf"
    fake.write_text("Course notes, not a PDF", encoding="utf-8")
    with pytest.raises(ValueError, match="not a PDF"):
        sources.read_file(fake)
    good = tmp_path / "good.pdf"
    write_pdf(good, ["Quiz due Oct 5, 2026 " * 6, "Second page"])
    truncated = tmp_path / "truncated.pdf"
    truncated.write_bytes(good.read_bytes()[:120])
    with pytest.raises(ValueError, match="damaged or truncated"):
        sources.read_file(truncated)


@pytest.mark.parametrize("algorithm", ["RC4-128", "AES-128", "AES-256"])
def test_password_protected_pdf_says_how_to_unlock_it(tmp_path: Path, algorithm: str) -> None:
    pytest.importorskip("cryptography")
    plain, locked = tmp_path / "plain.pdf", tmp_path / "locked.pdf"
    write_pdf(plain, ["Quiz due Oct 5, 2026 " * 6])
    writer = PdfWriter(clone_from=plain)
    writer.encrypt("secret", algorithm=algorithm)
    writer.write(locked)
    with pytest.raises(ValueError, match="password-protected.*unlocked copy"):
        sources.read_file(locked)


def test_owner_password_only_pdf_still_reads(tmp_path: Path) -> None:
    pytest.importorskip("cryptography")
    plain, locked = tmp_path / "plain.pdf", tmp_path / "locked.pdf"
    write_pdf(plain, ["Quiz due Oct 5, 2026 " * 6])
    writer = PdfWriter(clone_from=plain)
    writer.encrypt("", owner_password="owner", algorithm="AES-128")
    writer.write(locked)
    assert "Quiz due Oct 5, 2026" in sources.read_file(locked)[0].text


@pytest.mark.parametrize(
    "error",
    [
        TypeError("NoneType is not iterable"),
        LimitReachedError("loop"),
        KeyError("/Pages"),
        RecursionError(),
        AttributeError("x"),
        IndexError("y"),
    ],
)
def test_any_pypdf_failure_becomes_a_value_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    source = tmp_path / "broken.pdf"
    write_pdf(source, ["Quiz due Oct 5, 2026 " * 6])

    def explode(*args: object, **kwargs: object) -> None:
        raise error

    monkeypatch.setattr(sources, "PdfReader", explode)
    with pytest.raises(ValueError, match="damaged or truncated"):
        sources.read_file(source)


def test_a_page_whose_text_cannot_be_extracted_falls_back_to_ocr_then_skips(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "three.pdf"
    write_pdf(source, ["Page one " * 12, "Page two " * 12, "Page three " * 12])
    from pypdf import PageObject

    original = PageObject.extract_text

    def flaky(self: PageObject, *args: Any, **kwargs: Any) -> str:
        if self.page_number == 1:
            raise TypeError("uninterpretable font")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(PageObject, "extract_text", flaky)
    use_engine(monkeypatch, ocr_result())
    pages = sources.read_file(source)
    assert [bool(p.text.strip()) for p in pages] == [True, False, True]
    assert "Page 2" in pages[1].notes[0]


def test_unrenderable_page_is_skipped_and_named_while_other_pages_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "scans.pdf"
    write_pdf(source, ["Final exam December 15, 2026 " * 4, None])
    import pypdfium2 as pdfium

    real_document = pdfium.PdfDocument

    class Doc:
        def __init__(self, path: str) -> None:
            self.inner = real_document(path)

        def __getitem__(self, number: int) -> object:
            raise pdfium.PdfiumError("Failed to load page")

        def close(self) -> None:
            self.inner.close()

    monkeypatch.setattr(sources.pdfium, "PdfDocument", Doc)
    use_engine(monkeypatch, ocr_result("never used"))
    pages = sources.read_file(source)
    assert "December 15" in pages[0].text
    assert "Page 2" in pages[1].notes[0] and "skipped" in pages[1].notes[0]


def test_import_file_survives_reader_exceptions_and_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path / "w.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    source = tmp_path / "x.pdf"
    write_pdf(source, ["Quiz due Oct 5, 2026 " * 6])
    for error in (TypeError("boom"), LimitReachedError("loop"), ZeroDivisionError("odd"), MemoryError()):

        def reader(path: Path, error: Exception = error) -> list[Page]:
            raise error

        monkeypatch.setattr("syllabus_app.application.read_file", reader)
        with pytest.raises(ValueError, match="Could not read"):
            import_file(store, course, source)
    assert not store.candidates(course.id) and store.db.execute("SELECT count(*) FROM sources").fetchone()[0] == 0
    store.close()


def test_import_file_keeps_the_specific_reader_message_and_page_notes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path / "w.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    latin = tmp_path / "latin.txt"
    latin.write_bytes("Caf\xe9".encode("latin-1"))
    with pytest.raises(ValueError, match="Re-save it as UTF-8"):
        import_file(store, course, latin)
    pages = [Page("Quiz 1 due October 5, 2026", True, ("Page 2: OCR failed and the page was skipped",))]
    monkeypatch.setattr("syllabus_app.application.read_file", lambda path, progress=None: pages)
    note = tmp_path / "scan.pdf"
    note.write_bytes(b"synthetic")
    imported = import_file(store, course, note)
    assert "Page 2: OCR failed and the page was skipped" in imported.warnings
    store.close()


def test_mutated_pdfs_never_escape_as_exceptions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base = tmp_path / "base.pdf"
    write_pdf(base, ["Quiz 1 due October 5, 2026 and the lecture is Tuesday " * 3, "Second page " * 20, None])
    raw = base.read_bytes()
    use_engine(monkeypatch, ocr_result("Quiz 1 due October 5, 2026"))
    rnd = random.Random(11)
    victim = tmp_path / "mutant.pdf"
    for n in range(60):
        data = bytearray(raw)
        mode = n % 5
        if mode == 0:
            data = data[: rnd.randrange(100, len(data))]
        elif mode == 1:
            for _ in range(rnd.randrange(1, 30)):
                data[rnd.randrange(len(data))] = rnd.randrange(256)
        elif mode == 2:
            start = rnd.randrange(len(data))
            del data[start : start + rnd.randrange(1, 400)]
        elif mode == 3:
            start = rnd.randrange(len(data))
            data[start:start] = bytes(rnd.randrange(256) for _ in range(rnd.randrange(1, 200)))
        else:
            for _ in range(3):
                start = rnd.randrange(len(data))
                data[start : start + 8] = b"\x00" * 8
        victim.write_bytes(bytes(data))
        try:
            sources.read_file(victim)
        except ValueError:
            pass  # a clear message is the expected failure; anything else fails the test


def test_source_verifier_detects_content_and_reader_changes(tmp_path: Path) -> None:
    source = tmp_path / "sample.pdf"
    write_pdf(source, ["Exam November 19, 2026", None])
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    assert inspect_source(source, ExpectedSource(source.name, digest, ("text", "ocr"))) == []
    assert inspect_source(source, ExpectedSource(source.name, digest, ("text", "text")))
    assert inspect_source(source, ExpectedSource(source.name, "0" * 64, ("text", "ocr")))


def test_a_date_read_from_a_low_confidence_ocr_box_is_not_auto_resolved() -> None:
    from syllabus_app.extraction import extract

    page = Page("Quiz 1 due Oct 5, 2026\nFinal exam Oct 12, 2026", True, uncertain=("Quiz 1 due Oct 5, 2026",))
    found = {item.title: item for item in extract([page], "1" * 32, "2" * 32, 2026).items}
    assert found["Quiz 1"].day is None and "Low-confidence OCR" in " ".join(found["Quiz 1"].warnings)
    assert found["Final exam"].day == "2026-10-12"


def test_scanned_table_cells_keep_their_dates_when_the_columns_are_far_apart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "due.pdf"
    inked_page(source)
    rows = [("Nov 5, 2026 Sorting", 90, "Quiz 41", 456), ("Nov 10, 2026 Graphs", 90, "Homework 16 due", 471)]
    boxes, texts = [], []
    for number, (left_text, left, right_text, right) in enumerate(rows):
        top = 200 + number * 50
        boxes += [
            [(left, top), (left + 240, top), (left + 240, top + 30), (left, top + 30)],
            [(right, top), (right + 200, top), (right + 200, top + 30), (right, top + 30)],
        ]
        texts += [left_text, right_text]
    use_engine(monkeypatch, SimpleNamespace(txts=tuple(texts), boxes=boxes, scores=(0.99,) * len(texts)))
    [page] = sources.read_file(source)
    from syllabus_app.extraction import extract

    found = {item.title: item.day for item in extract([page], "1" * 32, "2" * 32, 2026).items}
    assert found == {"Quiz 41": "2026-11-05", "Homework 16": "2026-11-10"}
