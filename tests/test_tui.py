"""Operate the interactive interface with keyboard/mouse and a real local simulation."""

import asyncio
from contextlib import closing
from pathlib import Path
from threading import Event

from textual.widgets import Button, Checkbox, DirectoryTree, Input, OptionList, RichLog, Select, TextArea

from syllabus_app.application import add_manual, import_text
from syllabus_app.domain import Course
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.tui import CalendarApp
from syllabus_app.tui_widgets import FilePicker, PromptPane


def workspace(path: Path) -> Course:
    with closing(Store(path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        return course


async def until(app, ready, what, timeout=15):
    """Wait for `ready()`; the app announces every prompt it mounts, so there is no polling interval to tune."""

    async def wait():
        async with app.activity:
            await app.activity.wait_for(lambda: bool(app.failure) or ready())

    try:
        await asyncio.wait_for(wait(), timeout)
    except TimeoutError:
        raise AssertionError(f"Expected {what}; actual {app.active_request}") from None
    if app.failure:
        raise app.failure


def mounted_prompt(app):
    request = app.active_request
    panes = list(app.query(PromptPane))
    return request if request and panes and panes[0].prompt is request.prompt and panes[0].is_mounted else None


async def wait_prompt(app, pilot, title=None, *, home=False, error=False):
    def ready():
        request = mounted_prompt(app)
        return bool(
            request
            and (not home or request.prompt.home)
            and (title is None or title in request.prompt.title)
            and (not error or request.prompt.error)
        )

    await until(app, ready, title or "the home menu")
    await settle(pilot)  # the prompt is mounted; let its layout and queued messages finish before assertions
    return app.active_request


async def settle(pilot):
    await pilot.wait_for_scheduled_animations()
    await pilot.pause()


async def wait_for(pilot, condition, what, timeout=15):
    """Poll a layout/state condition after `settle`, with a generous deadline instead of a fixed sleep."""

    async def poll():
        while not condition():
            await pilot.pause(0.02)

    try:
        await asyncio.wait_for(poll(), timeout)
    except TimeoutError:
        raise AssertionError(f"Timed out waiting for {what}") from None


async def choose(app, pilot, label):
    request = app.active_request
    assert request and request.prompt.kind == "choice"
    index = next(i for i, value in enumerate(request.prompt.options) if label in value)
    choices = app.query_one(OptionList)
    choices.focus()
    choices.highlighted = index
    await pilot.press("enter")


async def escape_to_home(app, pilot):
    """Esc steps back one level at a time (form, then menu, then Home): press it until Home is showing."""
    for _ in range(6):
        request = app.active_request
        if request and request.prompt.home:
            return
        await pilot.press("escape")
        await wait_prompt(app, pilot)
    raise AssertionError("Esc never reached the home menu")


async def fill(app, pilot, **values):
    for key, value in values.items():
        app.query_one("#" + key, Input).value = value
    await pilot.pause()
    assert await pilot.click("#submit")


async def quit_app(app, pilot):
    await pilot.press("ctrl+q")
    assert await asyncio.to_thread(app.session_finished.wait, 15), "the session did not finish after Ctrl+Q"
    assert app.failure is None


def test_direct_exam_form_validation_and_cancel(tmp_path):
    workspace(tmp_path)

    async def journey():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(100, 38)) as pilot:
            await wait_prompt(app, pilot, home=True)
            await pilot.press("enter")  # The first home action directly opens the form.
            await wait_prompt(app, pilot, "Add exam")
            await pilot.resize_terminal(80, 24)
            await pilot.pause()
            log = app.query_one(RichLog)
            assert log.virtual_size.width <= log.scrollable_content_region.width
            await fill(app, pilot, title="Midterm 1", day="2026-02-30", start="15:00", end="17:00")
            await wait_prompt(app, pilot, "Add exam", error=True)
            with closing(Store(tmp_path / "work.sqlite3")) as store:
                assert not store.items()
            assert app.query_one("#title", Input).value == "Midterm 1"
            await fill(app, pilot, day="2026-12-18")
            await wait_prompt(app, pilot, home=True)
            with closing(Store(tmp_path / "work.sqlite3")) as store:
                item = store.items()[0]
                assert (item.title, item.day, item.kind, item.review_status) == (
                    "Midterm 1",
                    "2026-12-18",
                    "exam",
                    "confirmed",
                )
                assert item.start == "15:00" and item.end == "17:00" and item.revision == 1
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Add exam")
            app.query_one("#title", Input).value = "Cancel me"
            await pilot.press("escape")  # First Esc only warns: typed input is never thrown away silently.
            await pilot.pause()
            assert "Press Esc again" in str(app.query_one("#validation").render())
            await pilot.press("escape")
            await wait_prompt(app, pilot, home=True)
            await quit_app(app, pilot)
        with closing(Store(tmp_path / "work.sqlite3")) as store:
            assert len(store.items()) == 1

    asyncio.run(journey())


def test_first_setup_can_skip_google_and_save_undated_work(tmp_path):
    async def journey():
        app = CalendarApp(tmp_path, simulate=True, setup=True)
        async with app.run_test(size=(100, 36)) as pilot:
            await wait_prompt(app, pilot, "Connect or select Google")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Courses")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Course name/code")
            await fill(app, pilot, answer="NEW 101")
            await wait_prompt(app, pilot, "Term")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Course year")
            await fill(app, pilot, answer="2026")
            await wait_prompt(app, pilot, "IANA time zone")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Save this course")
            await pilot.press("enter")  # Enter performs the action the student chose.
            await wait_prompt(app, pilot, home=True)
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Add exam")
            await fill(app, pilot, title="Exam date TBA")
            await wait_prompt(app, pilot, home=True)
            await quit_app(app, pilot)

    asyncio.run(journey())
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        assert store.course(store.setting("course")).name == "NEW 101"
        assert store.setting("target") is None and store.setting("google_client") is None
        item = store.items()[0]
        assert item.day is None and item.review_status == "draft"


def test_suggested_exam_merge_is_enter_and_custom_is_second(tmp_path):
    course = workspace(tmp_path)
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        old = add_manual(store, course, "Exam 1", "2026-12-15", "17:00", kind="exam", reviewed=True)
        import_text(store, course, "Midterm 1 on December 16, 2026 at 18:00.")

    async def journey():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(110, 40)) as pilot:
            await wait_prompt(app, pilot, home=True)
            await choose(app, pilot, "Review suggested")
            await wait_prompt(app, pilot, "choose one to review")
            await pilot.press("enter")
            request = await wait_prompt(app, pilot, "Review this proposal")
            assert request.prompt.options[0].startswith("Suggested — merge")
            assert request.prompt.options[1] == "Custom / fix"
            assert app.query_one(OptionList).highlighted == 0
            await pilot.press("enter")
            await wait_prompt(app, pilot, home=True)
            await quit_app(app, pilot)

    asyncio.run(journey())
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        merged = store.items()[0]
        assert len(store.items()) == 1 and merged.id == old.id
        assert merged.day == old.day and merged.review_status == "draft"
        assert len(merged.evidence) == 2 and not store.candidates(course.id)


def test_custom_merge_then_edit_saved_item_and_restart(tmp_path):
    course = workspace(tmp_path)
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        old = add_manual(store, course, "Exam 1", "2026-12-15", "17:00", kind="exam", reviewed=True)
        import_text(store, course, "Midterm 1 on December 16, 2026 at 18:00.")

    async def journey():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(110, 40)) as pilot:
            await wait_prompt(app, pilot, home=True)
            await choose(app, pilot, "Review suggested")
            await wait_prompt(app, pilot, "choose one to review")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Review this proposal")
            await pilot.press("down", "enter")  # Custom / fix is the second choice.
            await wait_prompt(app, pilot, "Save this imported work")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Choose the same exam")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Merge into saved work")
            assert app.query_one("#day", Input).value == old.day
            app.query_one("#important", Checkbox).value = True
            await fill(app, pilot, day="2026-12-16", start="18:00", tags="exam, revised", reminder="60")
            await wait_prompt(app, pilot, "Go to Sync")  # The review ends with a summary and a direct route to Sync.
            await pilot.press("enter")  # Default is Not now; nothing is sent.
            await wait_prompt(app, pilot, home=True)
            await choose(app, pilot, "My work")
            await wait_prompt(app, pilot, "Choose work to view")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Work actions")
            await pilot.press("down", "enter")
            await wait_prompt(app, pilot, "Edit work")
            assert app.query_one("#important", Checkbox).value
            assert app.query_one("#tags", Input).value == "exam, revised"
            await fill(app, pilot, title="Final presentation", reminder="--1")
            request = await wait_prompt(app, pilot, "Edit work", error=True)
            assert "default" in request.prompt.error and "invalid literal" not in request.prompt.error
            app.query_one("#kind", Select).value = "other"
            await fill(app, pilot, reminder="-1")
            await wait_prompt(app, pilot, home=True)
            await quit_app(app, pilot)
        # A new UI session reopens the same item, organization and selected course.
        reopened = CalendarApp(tmp_path, simulate=True)
        async with reopened.run_test(size=(80, 24)) as pilot:
            await wait_prompt(reopened, pilot, home=True)
            await choose(reopened, pilot, "My work")
            request = await wait_prompt(reopened, pilot, "Choose work to view")
            assert len(request.prompt.options) == 1 and "Final presentation" in request.prompt.options[0]
            await quit_app(reopened, pilot)

    asyncio.run(journey())
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        item = store.item(old.id)
        assert item.kind == "other" and item.reminder_minutes == -1
        assert item.day == "2026-12-16" and item.start == "18:00"
        assert item.review_status == "confirmed" and len(item.evidence) == 4
        assert store.setting("course") == course.id and not store.candidates(course.id)


def test_ambiguous_default_preserves_proposal_and_custom_new_is_one_form(tmp_path):
    course = workspace(tmp_path)
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        add_manual(store, course, "Exam 1", "2026-12-15", kind="exam", reviewed=True)
        add_manual(store, course, "Exam 1", "2026-12-16", kind="exam", reviewed=True)
        import_text(store, course, "Midterm 1 on December 20, 2026.")

    async def journey():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(110, 40)) as pilot:
            await wait_prompt(app, pilot, home=True)
            await choose(app, pilot, "Review suggested")
            await wait_prompt(app, pilot, "choose one to review")
            await pilot.press("enter")
            request = await wait_prompt(app, pilot, "Review this proposal")
            assert "leave pending" in request.prompt.options[0]
            await pilot.press("enter")
            await wait_prompt(app, pilot, home=True)
            with closing(Store(tmp_path / "work.sqlite3")) as store:
                assert len(store.items()) == 2 and len(store.candidates(course.id)) == 1
            await choose(app, pilot, "Review suggested")
            await wait_prompt(app, pilot, "choose one to review")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Review this proposal")
            await pilot.press("down", "enter")
            await wait_prompt(app, pilot, "Save this imported work")
            await pilot.press("down", "enter")
            await wait_prompt(app, pilot, "Review imported work")
            await fill(app, pilot, title="Exam 2", day="2026-12-20")
            await wait_prompt(app, pilot, "Go to Sync")
            await pilot.press("enter")  # Default is Not now: nothing is sent.
            await wait_prompt(app, pilot, home=True)
            await quit_app(app, pilot)

    asyncio.run(journey())
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        item = next(item for item in store.items() if item.title == "Exam 2")
        assert len(store.items()) == 3 and item.revision == 1 and item.review_status == "confirmed"
        assert len(item.evidence) == 2 and not store.candidates(course.id)


def test_removed_work_has_an_explicit_restore_without_losing_identity(tmp_path):
    course = workspace(tmp_path)
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        old = add_manual(store, course, "Exam", "2026-12-18", kind="exam", reviewed=True)

    async def journey():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(100, 38)) as pilot:
            await wait_prompt(app, pilot, home=True)
            await choose(app, pilot, "My work")
            await wait_prompt(app, pilot, "Choose work to view")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Work actions")
            await choose(app, pilot, "Remove this item")
            await wait_prompt(app, pilot, "locally?")
            await pilot.press("enter")  # Enter removes: the student chose Remove.
            await wait_prompt(app, pilot, home=True)
            assert any(
                "Marked Exam for removal" in line and "never sent to Google" in line for line in app.output_lines
            )
            await choose(app, pilot, "My work")
            request = await wait_prompt(app, pilot, "Choose work to view")
            assert request.prompt.options == ("Removed work (1) — view or restore",)
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Removed work — restore")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Restore this removed item")
            await pilot.press("down", "enter")  # Keep removed.
            await wait_prompt(app, pilot, home=True)
            assert any("Kept removed" in line for line in app.output_lines)
            with closing(Store(tmp_path / "work.sqlite3")) as store:
                assert store.item(old.id).review_status == "removed"
            await choose(app, pilot, "My work")
            await wait_prompt(app, pilot, "Choose work to view")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Removed work — restore")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Restore this removed item")
            await pilot.press("enter")  # Enter restores.
            await wait_prompt(app, pilot, home=True)
            await quit_app(app, pilot)

    asyncio.run(journey())
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        assert len(store.items()) == 1 and store.item(old.id).review_status == "draft"
        assert store.item(old.id).day == old.day and store.item(old.id).evidence == old.evidence


def test_remove_syllabus_cancel_approve_and_recover_class_schedule(tmp_path):
    course = workspace(tmp_path)
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        wrong = import_text(store, course, "Final exam December 15, 2026", "wrong.txt")
        import_text(store, course, "Lectures: Tue + Thu, 5:30-7:15 pm\nOffice hours: Wed 16:30-17:30", "correct.txt")
        schedule = store.meeting_proposals(course.id)[0]
        store.save_meetings(schedule, (), [], course)

    async def journey():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(100, 38)) as pilot:
            for approve in (False, True):
                await wait_prompt(app, pilot, home=True)
                await choose(app, pilot, "Syllabi / remove")
                await wait_prompt(app, pilot, "Syllabi for")
                await choose(app, pilot, "wrong.txt")
                await wait_prompt(app, pilot, "Syllabus actions")
                await choose(app, pilot, "Remove this syllabus")
                request = await wait_prompt(app, pilot, "Remove this syllabus from")
                assert request.prompt.selected == 0 and request.prompt.options[0] == "Remove syllabus"
                assert any("Dismiss suggestion:" in line and "Final exam" in line for line in app.output_lines)
                if not approve:
                    await pilot.press("down")
                await pilot.press("enter")
                await wait_prompt(app, pilot, home=True)
                assert any(
                    ("Syllabus wrong.txt removed: 1 suggestions dismissed" if approve else "Syllabus kept") in line
                    for line in app.output_lines
                )
                with closing(Store(tmp_path / "work.sqlite3")) as store:
                    assert store.source_removed(wrong.id) == approve
                    assert bool(store.candidates(course.id)) != approve
            await choose(app, pilot, "Review suggested")
            await wait_prompt(app, pilot, home=True)
            assert any("No pending proposals" in line for line in app.output_lines)
            await choose(app, pilot, "Class meetings")
            request = await wait_prompt(app, pilot, "Class schedule source")
            assert len(request.prompt.options) == 1 and "previously reviewed" in request.prompt.options[0]
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Confirm semester start")
            await fill(app, pilot, answer="2026-09-01")
            await wait_prompt(app, pilot, "Confirm semester end")
            await fill(app, pilot, answer="2026-09-03")
            await wait_prompt(app, pilot, "Confirm extra holidays")
            await fill(app, pilot, answer="-")
            request = await wait_prompt(app, pilot, "Confirm weekdays")
            assert request.prompt.value == "Tuesday Thursday"
            await pilot.press("enter")
            request = await wait_prompt(app, pilot, "Confirm class start")
            assert request.prompt.value == "17:30"
            await pilot.press("enter")
            request = await wait_prompt(app, pilot, "Confirm class end")
            assert request.prompt.value == "19:15"
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Class reminder")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Save 2 class sessions?")
            await choose(app, pilot, "Save the shown sessions")
            await wait_prompt(app, pilot, home=True)
            await quit_app(app, pilot)

    asyncio.run(journey())
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        assert [(i.day, i.start, i.end) for i in store.items()] == [
            ("2026-09-01", "17:30", "19:15"),
            ("2026-09-03", "17:30", "19:15"),
        ]
        assert all(i.review_status == "confirmed" for i in store.items())
        assert not store.candidates(course.id)


def test_calendar_selection_safe_sync_repeat_and_typed_clear(tmp_path):
    course = workspace(tmp_path)
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        add_manual(store, course, "Exam", "2026-12-18", "15:00", kind="exam", reviewed=True)

    async def journey():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(110, 40)) as pilot:
            await wait_prompt(app, pilot, home=True)
            await choose(app, pilot, "Google Calendar")
            await wait_prompt(app, pilot, "Simulation connection")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Choose a calendar")
            choices = app.query_one(OptionList)
            assert choices.options[2].disabled
            await pilot.press("end")
            assert choices.highlighted != 2
            await pilot.press("home", "enter")
            await wait_prompt(app, pilot, "Select this target")
            await pilot.press("enter")
            await wait_prompt(app, pilot, home=True)
            assert any(line.startswith("Calendar selected:") for line in app.output_lines)
            await choose(app, pilot, "Sync changes")
            await wait_prompt(app, pilot, "1 create")
            await pilot.press("tab", "enter")  # Tab to Don't send.
            await wait_prompt(app, pilot, home=True)
            assert any("nothing was sent" in line for line in app.output_lines)
            with closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
                assert not provider.app_events(provider.calendars()[0])
            await choose(app, pilot, "Sync changes")
            await wait_prompt(app, pilot, "1 create")
            pane = app.query_one(PromptPane)
            await pilot.press("enter")  # No deletions in the preview, so Enter sends.
            await wait_prompt(app, pilot, home=True)
            assert any("Sync finished: 1 of 1 changes succeeded" in line for line in app.output_lines)
            pane.submit()  # A late click on the old prompt cannot select a new action.
            assert app.active_request and app.active_request.prompt.home
            await choose(app, pilot, "Sync changes")
            await wait_prompt(app, pilot, home=True)
            with closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
                assert len(provider.app_events(provider.calendars()[0])) == 1
            await choose(app, pilot, "Google Calendar")
            await wait_prompt(app, pilot, "Simulation connection")
            await choose(app, pilot, "Clear app events")
            await wait_prompt(app, pilot, "Clear through")
            await fill(app, pilot, answer="2026-12-31")
            request = await wait_prompt(app, pilot, "Confirm calendar deletion")
            assert app.query_one("#answer", Input).value == ""
            assert app.query_one("#submit", Button).disabled
            app.query_one("#answer", Input).value = "DELETE everything"
            await pilot.press("enter")
            assert app.active_request is request and app.query_one("#submit", Button).disabled
            await fill(app, pilot, answer=request.prompt.phrase)
            await wait_prompt(app, pilot, home=True)
            await quit_app(app, pilot)

    asyncio.run(journey())
    with closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
        assert not provider.app_events(provider.calendars()[0])


def test_multiline_paste_and_search_with_small_terminal(tmp_path):
    workspace(tmp_path)

    async def journey():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(80, 24)) as pilot:
            await wait_prompt(app, pilot, home=True)
            await pilot.press("ctrl+f")
            await pilot.press(*"Paste")
            assert app.query_one(OptionList).option_count == 1
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Paste an announcement")
            app.query_one(TextArea).load_text("Exam 1 December 18, 2026 at 15:00.\nProject outline date TBA.")
            await pilot.press("ctrl+enter")
            await wait_prompt(app, pilot, home=True)
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Add exam")
            assert app.query_one("#submit", Button).region.bottom <= app.size.height
            await pilot.press(*"Special date", "tab", "tab")
            assert app.focused is app.query_one("#day", Input)
            await pilot.press(*"2026-12-20", "ctrl+enter")
            await wait_prompt(app, pilot, home=True)
            await quit_app(app, pilot)

    asyncio.run(journey())
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        assert len(store.candidates(store.setting("course"))) == 2
        assert store.items()[0].title == "Special date" and store.items()[0].day == "2026-12-20"


def test_file_browser_uses_filename_and_missing_path_keeps_form(tmp_path):
    workspace(tmp_path)
    inputs = tmp_path / "input folder"
    inputs.mkdir()
    source = inputs / "syllabus.txt"
    source.write_text("Exam 1 December 18, 2026.", encoding="utf-8")

    async def journey():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(100, 36)) as pilot:
            await wait_prompt(app, pilot, home=True)
            await choose(app, pilot, "Import a syllabus")
            await wait_prompt(app, pilot, "Choose a syllabus")
            await fill(app, pilot, answer=str(inputs))
            request = await wait_prompt(app, pilot, "Choose a syllabus", error=True)
            assert "folder" in request.prompt.error
            assert await pilot.click("#browse")
            await pilot.pause()
            assert isinstance(app.screen, FilePicker)
            await pilot.press("escape")
            await pilot.pause()
            assert not isinstance(app.screen, FilePicker)
            assert app.query_one("#answer", Input).value == str(inputs)
            assert await pilot.click("#browse")
            await wait_for(
                pilot,
                lambda: isinstance(app.screen, FilePicker) and bool(app.screen.query_one(DirectoryTree).root.children),
                "the file picker to list the folder",
            )
            await pilot.press("down", "enter")
            await pilot.pause()
            assert app.screen.query_one("#use-file", Button).disabled is False
            assert await pilot.click("#use-file")
            await pilot.pause()
            assert app.query_one("#answer", Input).value == str(source)
            assert await pilot.click("#submit")
            await wait_prompt(app, pilot, home=True)
            await quit_app(app, pilot)

    asyncio.run(journey())


def test_quitting_during_work_waits_for_completion_without_hanging(tmp_path, monkeypatch):
    import syllabus_app.terminal as module
    from syllabus_app.application import import_file as real_import

    workspace(tmp_path)
    source = tmp_path / "source.txt"
    source.write_text("Exam 1 December 18, 2026.", encoding="utf-8")
    started, release = Event(), Event()

    def slow_import(*args):
        started.set()
        assert release.wait(5)
        return real_import(*args)

    monkeypatch.setattr(module, "import_file", slow_import)

    async def journey():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(100, 36)) as pilot:
            try:
                await wait_prompt(app, pilot, home=True)
                await choose(app, pilot, "Import a syllabus")
                await wait_prompt(app, pilot, "Choose a syllabus")
                await fill(app, pilot, answer=str(source))
                assert await asyncio.to_thread(started.wait, 5)
                await pilot.press("ctrl+q")
                assert app.stopping.is_set() and not app.session_finished.is_set()
            finally:
                release.set()
            assert await asyncio.to_thread(app.session_finished.wait, 15) and app.failure is None

    asyncio.run(journey())
