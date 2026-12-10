"""Keys never reach a prompt nobody can see, quitting cancels an import, Esc never drops typed data (#160, #162)."""

import asyncio
import time
from contextlib import closing
from threading import Event

from syllabus_app.application import add_manual
from syllabus_app.domain import Page
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.sync import select_target
from syllabus_app.tui import CalendarApp
from test_tui import choose, fill, settle, wait_for, wait_prompt, workspace
from test_tui_actions import drive, open_store


def validation(app) -> str:
    return str(app.query_one("#validation").render())


def test_esc_after_a_validation_error_still_warns_before_discarding(tmp_path):
    workspace(tmp_path)

    async def journey(app, pilot):
        await pilot.press("enter")  # Add exam or special date
        await wait_prompt(app, pilot, "Add exam")
        await fill(app, pilot, title="Midterm", day="2026-02-30")
        request = await wait_prompt(app, pilot, "Add exam", error=True)
        await pilot.press("escape")
        await wait_for(pilot, lambda: "Press Esc again" in validation(app), "the discard warning")
        assert app.active_request is request or app.active_request.prompt.title == "Add exam or special date"
        await pilot.press("escape")
        await wait_prompt(app, pilot, home=True)

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert not store.items()


def test_too_small_window_blocks_the_hidden_prompt_and_focus_returns(tmp_path):
    course = workspace(tmp_path)
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        add_manual(store, course, "Exam", "2026-12-18", "15:00", kind="exam", reviewed=True)
        with closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
            select_target(store, provider, "primary")

    async def journey(app, pilot):
        await choose(app, pilot, "Sync changes")
        request = await wait_prompt(app, pilot, "1 create")
        await pilot.resize_terminal(40, 12)
        await wait_for(pilot, lambda: app.has_class("toosmall"), "the too-small notice")
        await settle(pilot)
        await pilot.press("ctrl+s", "enter", "ctrl+enter", "f2", "escape")  # blind keys must do nothing
        await settle(pilot)
        assert app.active_request is request, "a hidden prompt answered a key"
        with closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
            assert not provider.app_events(provider.calendars()[0])
        await pilot.resize_terminal(100, 38)
        await wait_for(pilot, lambda: not app.has_class("toosmall"), "the notice to go away")
        await wait_for(pilot, lambda: app.focused is not None, "the keyboard to come back")
        assert app.focused.id in {"submit", "back"}
        await pilot.press("enter")  # now visible again, Enter sends the previewed change
        await wait_prompt(app, pilot, home=True)
        with closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
            assert len(provider.app_events(provider.calendars()[0])) == 1

    drive(tmp_path, journey)


def test_focus_returns_to_the_field_that_had_it(tmp_path):
    workspace(tmp_path)

    async def journey(app, pilot):
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Add exam")
        await pilot.press("tab", "tab")
        before = app.focused
        await pilot.resize_terminal(40, 12)
        await wait_for(pilot, lambda: app.has_class("toosmall"), "the too-small notice")
        await pilot.resize_terminal(100, 38)
        await wait_for(pilot, lambda: not app.has_class("toosmall"), "the notice to go away")
        await wait_for(pilot, lambda: app.focused is not None, "the keyboard to come back")
        assert app.focused is before

    drive(tmp_path, journey)


def test_ctrl_q_during_an_import_cancels_the_read_and_saves_nothing(tmp_path, monkeypatch):
    workspace(tmp_path)
    path = tmp_path / "scan.pdf"
    path.write_bytes(b"%PDF-1.4 placeholder")
    reached = Event()

    def reader(_path, progress):
        for number in range(1, 300):  # about six seconds if nothing cancels it
            progress(number, 300, True)
            if number == 2:
                reached.set()
            time.sleep(0.02)
        return [Page("Quiz 1 due October 5, 2026", True)]

    monkeypatch.setattr("syllabus_app.application.read_file", reader)

    async def main():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(100, 38)) as pilot:
            await wait_prompt(app, pilot, home=True)
            await choose(app, pilot, "Import a syllabus")
            await wait_prompt(app, pilot, "Choose a syllabus")
            await fill(app, pilot, answer=str(path))
            assert await asyncio.to_thread(reached.wait, 10)
            started = time.monotonic()
            await pilot.press("ctrl+q")
            assert await asyncio.to_thread(app.session_finished.wait, 15)
            assert time.monotonic() - started < 4, "quitting waited for the whole read"
            assert app.failure is None

    asyncio.run(main())
    with open_store(tmp_path) as store:
        course = store.courses()[0]
        assert not store.candidates(course.id) and not store.imported_sources(course.id)
