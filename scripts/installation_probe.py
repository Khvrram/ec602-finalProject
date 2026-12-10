"""Probe the installed package; invoked with an isolated interpreter by verify_install."""

import asyncio
from datetime import UTC, datetime
from importlib.metadata import version
import os
from pathlib import Path
import platform
import subprocess
import sys
import sysconfig

from PIL import Image, ImageDraw, ImageFont

import syllabus_app
from syllabus_app.application import import_file, import_text, weekly_view
from syllabus_app.meeting_review import review_meetings
from syllabus_app.terminal import Terminal
from syllabus_app.domain import Course, confirm, revise
from syllabus_app.google import GoogleConnection
from syllabus_app.google_auth import default_client_path
from syllabus_app.ics import export_calendar
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.sync import execute, preview, select_target
from syllabus_app.tui import CalendarApp
from syllabus_app.tui_widgets import PromptPane


async def interactive_probe(directory: Path) -> None:
    app = CalendarApp(directory, simulate=True)
    async with app.run_test(size=(80, 24)) as pilot:
        for _ in range(200):
            await pilot.pause(0.01)
            if app.failure:
                raise app.failure
            request = app.active_request
            if request and request.prompt.home and app.query(PromptPane):
                break
        else:
            raise AssertionError("Installed interactive home did not open")
        await pilot.press("ctrl+q")
        for _ in range(200):
            await pilot.pause(0.01)
            if app.session_finished.is_set():
                break
        assert app.session_finished.is_set() and app.failure is None


def main() -> int:
    directory = Path(sys.argv[1])
    directory.mkdir(parents=True)
    assert syllabus_app.__file__ is not None
    assert Path(syllabus_app.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    assert callable(GoogleConnection) and callable(default_client_path)
    print(
        f"Platform: {platform.system()} {platform.release()} / {platform.machine()} / Python {platform.python_version()}"
    )
    print(f"OCR: rapidocr {version('rapidocr')}, onnxruntime {version('onnxruntime')}")

    # A synthetic image-only PDF exercises PDFium, Pillow, actual models and ONNX.
    source = directory / "scanned syllabus.pdf"
    with Image.new("RGB", (1600, 450), "white") as scan:
        ImageDraw.Draw(scan).text(
            (70, 100), "Final exam December 15, 2026 at 15:00.", fill="black", font=ImageFont.load_default(size=44)
        )
        scan.save(source, "PDF", resolution=150)
    store = Store(directory / "work.sqlite3")
    provider = SimulatedProvider(directory / "simulation.sqlite3")
    try:
        course = Course.create("TRIAL Caf\u00e9", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        imported = import_file(store, course, source)
        assert imported.page_ocr == (True,)
        candidates = store.candidates(course.id)
        assert len(candidates) == 1, candidates
        item = candidates[0]
        assert (item.kind, item.day, item.start) == ("exam", "2026-12-15", "15:00"), item
        assert item.evidence[0].ocr and item.evidence[0].page == 1
        store.decide_candidate(item, item)
        draft = revise(item, important=True, tags=("trial",), reminder_minutes=5)
        store.save_item(draft, item.revision)
        approved = confirm(draft, course)
        store.save_item(approved, draft.revision)
        target = select_target(store, provider, "primary")
        results = execute(store, provider, preview(store, provider))
        assert len(results) == 1 and results[0].status == "success"
        store.close()
        store = Store(directory / "work.sqlite3")
        assert store.item(item.id) == approved
        assert not preview(store, provider).operations
        mapping = store.mapping(item.id, target.key)
        assert mapping is not None
        remote = provider.get(target, mapping["remote_id"])
        assert remote is not None and remote.payload["colorId"] == course.color
        assert remote.payload["reminders"]["overrides"] == [{"method": "popup", "minutes": 5}]
        now = datetime(2026, 12, 14, 12, tzinfo=UTC)
        assert len(weekly_view(store, now, course.timezone).week) == 1
        exported, count = export_calendar(store, now)
        assert count == 1 and "BEGIN:VEVENT" in exported
        print("PASS image-only PDF, expected deadline, review, storage, simulated sync, week and ICS")
        import_text(store, course, "Class times: T TR 13:30-15:15\nOffice hours: Wednesday 09:00-10:00")
        # source, semester start/end, holidays, weekdays, class start/end, reminder, save
        answers = iter(["1", "2026-09-01", "2026-09-03", "-", "", "", "", "15", "yes"])
        review_meetings(Terminal(store, read=lambda _: next(answers), write=lambda _: None))
        assert len([i for i in store.items() if i.kind == "meeting"]) == 2
        results = execute(store, provider, preview(store, provider))
        assert len(results) == 2 and all(r.status == "success" for r in results)
        assert not preview(store, provider).operations
        print("PASS installed class detection, semester review and repeat-safe sync")
    finally:
        provider.close()
        store.close()
    entrypoint = Path(sysconfig.get_path("scripts")) / (
        "syllabus-calendar.exe" if os.name == "nt" else "syllabus-calendar"
    )
    result = subprocess.run(
        [str(entrypoint), "--simulate", "--data-dir", str(directory)],
        input="4\nAmerica/New_York\n2026-12-15\nyes\nno\n8\n",
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=True,
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    assert "TRIAL Caf\u00e9" in result.stdout and "Final exam" in result.stdout
    assert "Saved work is ready" in result.stdout and "Could not" not in result.stdout
    print("PASS installed terminal entrypoint, Unicode/spaced paths and saved weekly review")
    clear_command = [str(entrypoint), "--simulate", "--data-dir", str(directory), "--clear-through", "2026-09-01"]
    cancelled = subprocess.run(
        clear_command,
        input="\n",
        text=True,
        encoding="utf-8",
        capture_output=True,
        env={**os.environ, "PYTHONUTF8": "1"},
        timeout=60,
    )
    assert cancelled.returncode == 2 and "Cancelled; no deletion" in cancelled.stdout
    cleared = subprocess.run(
        clear_command,
        input=f"DELETE {target.calendar_id} THROUGH 2026-09-01\n",
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=True,
        env={**os.environ, "PYTHONUTF8": "1"},
        timeout=60,
    )
    assert cleared.stdout.count("DELETED:") == 1 and "Google confirms it is gone" in cleared.stdout, cleared.stdout
    repeated = subprocess.run(
        clear_command,
        input="",
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=True,
        env={**os.environ, "PYTHONUTF8": "1"},
        timeout=60,
    )
    assert "No eligible events" in repeated.stdout
    store = Store(directory / "work.sqlite3")
    provider = SimulatedProvider(directory / "simulation.sqlite3")
    try:
        assert len(store.items()) == 3 and len(provider.app_events(target)) == 2
        assert not preview(store, provider).operations
    finally:
        provider.close()
        store.close()
    print("PASS installed clear command: cancellation, inclusive cutoff, verified deletion and no recreation")
    asyncio.run(interactive_probe(directory))
    print("PASS installed interactive terminal opens saved workspace at 80x24 and quits cleanly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
