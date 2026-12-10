"""Long imports: per-page progress, cancelling between pages, saving nothing (#109)."""

import asyncio
from contextlib import closing
from pathlib import Path
from threading import Event

import pytest
from pypdf import PdfWriter

from plain import Pick, run_plain
from syllabus_app import sources
from syllabus_app.application import import_file
from syllabus_app.domain import Course, Page
from syllabus_app.sources import ReadCancelled
from syllabus_app.store import Store
from test_readers import inked_page, ocr_result, use_engine, write_pdf
from test_tui import choose, fill, wait_prompt, workspace
from test_tui_actions import drive, open_store, said


def scanned_pdf(tmp_path: Path, pages: int) -> Path:
    """Page 1 has a text layer; every other page is a scan that needs OCR."""
    text, scan, source = tmp_path / "t.pdf", tmp_path / "s.pdf", tmp_path / "book.pdf"
    write_pdf(text, ["Final exam December 15, 2026 and enough other text to be clearly a real text layer page"])
    inked_page(scan)
    writer = PdfWriter()
    writer.append(text)
    for _ in range(pages - 1):
        writer.append(scan)
    writer.write(source)
    return source


@pytest.fixture
def local(tmp_path: Path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        yield store, course


def test_reader_reports_every_page_and_marks_the_scanned_ones(tmp_path, monkeypatch):
    source = scanned_pdf(tmp_path, 3)
    use_engine(monkeypatch, ocr_result("Quiz 1 due October 5, 2026"))
    seen: list[tuple[int, int, bool]] = []
    sources.read_file(source, lambda page, total, ocr: seen.append((page, total, ocr)))
    assert [s for s in seen if not s[2]] == [(1, 3, False), (2, 3, False), (3, 3, False)]
    assert [s for s in seen if s[2]] == [(2, 3, True), (3, 3, True)]


def test_cancelling_between_pages_stops_ocr_and_imports_nothing(tmp_path, monkeypatch, local):
    store, course = local
    source = scanned_pdf(tmp_path, 4)
    engine = use_engine(monkeypatch, ocr_result("Quiz 1 due October 5, 2026"))

    def cancel_on_page_three(page: int, total: int, ocr: bool) -> None:
        if ocr and page == 3:
            raise ReadCancelled

    with pytest.raises(ReadCancelled):
        import_file(store, course, source, cancel_on_page_three)
    assert len(engine.calls) == 1, "page 2 was read; the cancel took effect before page 3"
    assert not store.items() and not store.candidates(course.id) and not store.imported_sources(course.id)
    assert store.db.execute("SELECT count(*) FROM sources").fetchone()[0] == 0


def slow_reader(pages: int, interrupt_at: int | None = None, cancel_at: int | None = None):
    def read(path, progress=None):
        for number in range(1, pages + 1):
            if progress:
                progress(number, pages, True)
            if number == interrupt_at:
                raise KeyboardInterrupt
            if number == cancel_at:
                raise ReadCancelled
        return [Page("Quiz 1 due October 5, 2026", True)]
    return read


def import_plain(store, tmp_path, monkeypatch, reader):
    path = tmp_path / "scan.pdf"
    path.write_bytes(b"%PDF-1.4 placeholder")
    monkeypatch.setattr("syllabus_app.application.read_file", reader)
    return run_plain(store, [Pick("Import / Add work"), Pick("PDF or UTF-8"), str(path), Pick("Quit")])


def test_plain_import_prints_a_line_per_scanned_page(local, tmp_path, monkeypatch):
    store, _ = local
    out = import_plain(store, tmp_path, monkeypatch, slow_reader(3))
    for number in (1, 2, 3):
        assert f"Reading page {number} of 3 (scanned page, using OCR)..." in out
    assert "press Ctrl+C to cancel between pages" in out
    assert len(store.candidates(store.courses()[0].id)) == 1


@pytest.mark.parametrize("reader", [slow_reader(5, interrupt_at=3), slow_reader(5, cancel_at=3)],
                         ids=["ctrl-c", "cancelled"])
def test_plain_cancel_saves_nothing_and_returns_to_the_menu(local, tmp_path, monkeypatch, reader):
    store, course = local
    out = import_plain(store, tmp_path, monkeypatch, reader)
    assert "Reading page 3 of 5" in out and "Reading page 4 of 5" not in out
    assert "Import cancelled; nothing was saved from this file and your saved work is intact." in out
    assert "Input ended" not in out
    assert not store.candidates(course.id) and not store.imported_sources(course.id)


def test_interface_shows_progress_and_esc_cancels_between_pages(tmp_path, monkeypatch):
    workspace(tmp_path)
    path = tmp_path / "scan.pdf"
    path.write_bytes(b"%PDF-1.4 placeholder")
    reached, gate = Event(), Event()

    def reader(_path, progress):
        for number in (1, 2, 3):
            progress(number, 3, True)
            if number == 2:
                reached.set()
                assert gate.wait(10), "the test never released the reader"
        return [Page("Quiz 1 due October 5, 2026", True)]
    monkeypatch.setattr("syllabus_app.application.read_file", reader)

    async def journey(app, pilot):
        await choose(app, pilot, "Import a syllabus")
        await wait_prompt(app, pilot, "Choose a syllabus")
        await fill(app, pilot, answer=str(path))
        assert await asyncio.to_thread(reached.wait, 10)
        await pilot.pause()
        assert said(app, "Reading page 2 of 3 (scanned page, using OCR)...")
        status = str(app.query_one("#status").render())
        assert "Reading page 2 of 3 with OCR" in status and "Esc" in status
        assert not list(app.query("PromptPane")), "the answered prompt must not stay on screen while reading"
        await pilot.press("escape")
        gate.set()
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Import cancelled; nothing was saved from this file")
        assert not said(app, "Reading page 3 of 3")
    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert not store.candidates(store.courses()[0].id)
