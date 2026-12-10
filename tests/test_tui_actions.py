"""Interactive confirmations: Enter performs the chosen action, results are reported, layouts stay usable."""

import asyncio
from contextlib import closing
from pathlib import Path

import pytest
from textual.containers import VerticalScroll
from textual.widgets import Button, OptionList, Static

from syllabus_app.application import add_manual, import_text
from syllabus_app.domain import confirm
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.sync import select_target
from syllabus_app.tui import CalendarApp
from syllabus_app.tui_widgets import PromptPane
from test_tui import choose, escape_to_home, fill, quit_app, wait_for, wait_prompt, workspace


def drive(tmp_path: Path, journey, size=(100, 38), **options):
    """Run `journey(app, pilot)` in a simulated session and return the app's output lines."""
    lines: list[str] = []

    async def main():
        app = CalendarApp(tmp_path, simulate=True, **options)
        async with app.run_test(size=size) as pilot:
            await wait_prompt(app, pilot, home=True)
            await journey(app, pilot)
            lines.extend(app.output_lines)
            await quit_app(app, pilot)

    asyncio.run(main())
    return lines


def said(app, text):
    return any(text in line for line in app.output_lines)


def open_store(tmp_path):
    return closing(Store(tmp_path / "work.sqlite3"))


def test_remove_syllabus_enter_removes_and_escape_changes_nothing(tmp_path):
    """The owner's incident: Enter at the final confirmation must remove the syllabus and say so."""
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        source = import_text(store, course, "Final exam December 15, 2026\nMidterm October 20, 2026", "ec602_syl.pdf")

    async def journey(app, pilot):
        for key in ("escape", "enter"):
            await choose(app, pilot, "Syllabi / remove")
            await wait_prompt(app, pilot, "Syllabi for")
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Syllabus actions")
            await choose(app, pilot, "Remove this syllabus")
            await wait_prompt(app, pilot, "Remove this syllabus from")
            await pilot.press(key)
            await wait_prompt(app, pilot, home=True)
            with open_store(tmp_path) as store:
                assert store.source_removed(source.id) == (key == "enter")
            if key == "escape":
                assert said(app, "Cancelled. Previously saved work is preserved.")
            else:
                assert said(app, "Syllabus ec602_syl.pdf removed: 2 suggestions dismissed, 0 saved items removed")

    drive(tmp_path, journey)


def test_remove_syllabus_enter_removes_imported_classes_and_suggestions(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        source = import_text(
            store, course, "Lecture times: T TR 13:30-15:15\nFinal exam December 15, 2026", "ec602_syl.pdf"
        )
        from dataclasses import replace
        from datetime import date
        from syllabus_app.meetings import expand_meetings

        proposal = store.meeting_proposals(course.id)[0]
        drafts = expand_meetings(proposal, course, (1, 3), "13:30", "15:15", date(2026, 9, 1), date(2026, 9, 17), set())
        items = tuple(replace(confirm(i, course), revision=1) for i in drafts)
        store.save_meetings(proposal, items, [], course)
        assert len(items) == 6

    async def journey(app, pilot):
        await choose(app, pilot, "Syllabi / remove")
        await wait_prompt(app, pilot, "Syllabi for")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Syllabus actions")
        await choose(app, pilot, "Remove this syllabus")
        await wait_prompt(app, pilot, "Remove this syllabus from")
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "removed: 1 suggestions dismissed, 6 saved items removed, 0 shared items kept as drafts.")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert store.source_removed(source.id) and not store.candidates(course.id)
        assert all(i.review_status == "removed" for i in store.items())


def test_courses_create_edit_select_with_enter_only(tmp_path):
    workspace(tmp_path)

    async def journey(app, pilot):
        await choose(app, pilot, "Courses")
        await wait_prompt(app, pilot, "Courses")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Course name/code")
        await fill(app, pilot, answer="NEWCO")
        await wait_prompt(app, pilot, "Term")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Course year")
        await fill(app, pilot, answer="2026")
        await wait_prompt(app, pilot, "IANA time zone")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Save this course")
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Course saved: NEWCO (Fall 2026) is now the selected course")
        await choose(app, pilot, "Courses")
        await wait_prompt(app, pilot, "Courses")
        await choose(app, pilot, "Select course")
        request = await wait_prompt(app, pilot, "Select course")
        assert request.prompt.selected == 1  # The current course (NEWCO) is highlighted, not the first.
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Already using NEWCO; nothing changed.")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert [c.name for c in store.courses()] == ["DEMO", "NEWCO"]


def test_first_run_home_highlights_create_a_course(tmp_path):
    async def journey(app, pilot):
        request = app.active_request
        assert request.prompt.options[0].startswith("Create a course")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Courses")

    asyncio.run(_run_without_course(tmp_path, journey))


async def _run_without_course(tmp_path, journey):
    app = CalendarApp(tmp_path, simulate=True)
    async with app.run_test(size=(100, 38)) as pilot:
        await wait_prompt(app, pilot, home=True)
        await journey(app, pilot)
        await pilot.press("escape")
        await pilot.press("ctrl+q")


def two_drafts(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        draft = add_manual(store, course, "Draft dated", "2026-12-20", "10:00")
        confirmed = add_manual(store, course, "Confirmed", "2026-12-21", "10:00", reviewed=True)
    return course, draft, confirmed


def test_mark_done_keeps_review_state_and_enter_saves(tmp_path):
    _, draft, confirmed = two_drafts(tmp_path)

    async def journey(app, pilot):
        for title in ("Draft dated", "Confirmed"):
            await choose(app, pilot, "My work")
            await wait_prompt(app, pilot, "Choose work")
            request = app.active_request
            index = next(i for i, label in enumerate(request.prompt.options) if title in label)
            app.query_one(OptionList).highlighted = index
            await pilot.press("enter")
            await wait_prompt(app, pilot, "Work actions")
            await choose(app, pilot, "Mark done")
            await wait_prompt(app, pilot, "Mark done:")
            await pilot.press("enter")
            await wait_prompt(app, pilot, home=True)
            assert said(app, f"Marked done: {title}")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert (store.item(draft.id).done, store.item(draft.id).review_status) == (True, "draft")
        assert (store.item(confirmed.id).done, store.item(confirmed.id).review_status) == (True, "confirmed")


def test_remove_item_and_restore_enter_perform_and_report(tmp_path):
    _, _, confirmed = two_drafts(tmp_path)

    async def journey(app, pilot):
        await choose(app, pilot, "My work")
        request = await wait_prompt(app, pilot, "Choose work")
        app.query_one(OptionList).highlighted = next(
            i for i, o in enumerate(request.prompt.options) if "Confirmed" in o
        )
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Work actions")
        await choose(app, pilot, "Remove this item")
        await wait_prompt(app, pilot, "Remove Confirmed locally")
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Marked Confirmed for removal. It was never sent to Google, so Sync has nothing to delete.")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert store.item(confirmed.id).review_status == "removed"


def test_discard_and_confirm_proposals_in_one_pass_with_summary(tmp_path):
    course = workspace(tmp_path)
    text = (
        "Project outline due December 20, 2026 at 18:00.\nLab report due December 21, 2026 at 18:00.\n"
        "Reading quiz due December 22, 2026 at 18:00."
    )
    with open_store(tmp_path) as store:
        import_text(store, course, text)
        assert len(store.candidates(course.id)) == 3

    async def journey(app, pilot):
        await choose(app, pilot, "Review suggested work (3)")
        await wait_prompt(app, pilot, "Proposal 1 of 3")
        await pilot.press("enter")
        request = await wait_prompt(app, pilot, "Review this proposal")
        assert any(o.startswith("Save and confirm") for o in request.prompt.options)
        await choose(app, pilot, "Save and confirm")  # 1: confirmed in one step
        await wait_prompt(app, pilot, "Save this proposal as confirmed work")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Proposal 2 of 3")  # No trip through Home between proposals.
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Review this proposal")
        await choose(app, pilot, "Discard proposal")  # 2: discarded
        await wait_prompt(app, pilot, "Discard this proposal")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Proposal 3 of 3")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Review this proposal")
        await pilot.press("enter")  # 3: Suggested - keep as a new draft
        await wait_prompt(app, pilot, "Go to Sync now")
        assert said(
            app,
            "Review summary: 3 proposals decided, 0 still pending. "
            "Saved work: 1 ready for Sync, 1 dated drafts to confirm, 0 missing dates.",
        )
        await pilot.press("enter")  # Not now: cancelling never writes.
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Not syncing now — nothing was sent.")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert sorted((i.title, i.review_status) for i in store.items()) == [
            ("Project outline", "confirmed"),
            ("Reading quiz", "draft"),
        ]


def test_custom_fix_defaults_never_merge_into_an_unrelated_or_ambiguous_item(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        exam_a = add_manual(store, course, "Exam A", "2026-12-18", kind="exam", reviewed=True)
        import_text(store, course, "Project outline due December 20, 2026 at 18:00.")

    async def journey(app, pilot):
        await choose(app, pilot, "Review suggested")
        await wait_prompt(app, pilot, "choose one to review")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Review this proposal")
        await choose(app, pilot, "Custom / fix")
        request = await wait_prompt(app, pilot, "Save this imported work")
        assert request.prompt.selected == 1 and request.prompt.options[1].startswith("Edit and save as a separate")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Review imported work")
        await fill(app, pilot, title="Project outline")
        await wait_prompt(app, pilot, "Go to Sync")
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert store.item(exam_a.id) == exam_a and len(store.items()) == 2


def test_ambiguous_custom_merge_requires_an_explicit_choice(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        first = add_manual(store, course, "Assignment Alpha", "2026-12-10", kind="assignment")
        second = add_manual(store, course, "Assignment Alpha", "2026-12-11", kind="assignment", reviewed=True)
        import_text(store, course, "Assignment Alpha due December 15, 2026 at 17:00.")

    async def journey(app, pilot):
        await choose(app, pilot, "Review suggested")
        await wait_prompt(app, pilot, "choose one to review")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Review this proposal")
        await choose(app, pilot, "Custom / fix")
        await wait_prompt(app, pilot, "Save this imported work")
        await pilot.press("enter")  # Merge...
        request = await wait_prompt(app, pilot, "Choose the same exam or task")
        assert request.prompt.options[0].startswith("— choose the matching saved item")
        assert all("imported: 2026-12-15" in o for o in request.prompt.options[1:])
        await pilot.press("enter")  # Enter on the placeholder merges nothing.
        await wait_prompt(app, pilot, home=True)
        assert said(app, "No saved item chosen, so nothing was merged.")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert (
            store.item(first.id) == first and store.item(second.id) == second and len(store.candidates(course.id)) == 1
        )


def test_adding_a_duplicate_exam_asks_first(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        add_manual(store, course, "Exam A", "2026-12-15", "17:00", kind="exam", reviewed=True)

    async def journey(app, pilot):
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Add exam")
        await fill(app, pilot, title="Exam A", day="2026-12-15", start="17:00")
        await wait_prompt(app, pilot, "Save a second copy")
        await pilot.press("enter")  # Default: don't save.
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Not saved — the existing item was kept.")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert len(store.items()) == 1


def synced_workspace(tmp_path, count=1):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        for number in range(count):
            add_manual(
                store,
                course,
                f"Exam {number}",
                f"2026-12-{10 + number % 15:02d}",
                f"{8 + number % 10:02d}:00",
                kind="exam",
                reviewed=True,
            )
        with closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
            select_target(store, provider, "primary")
    return course


def test_sync_enter_sends_without_deletions_and_declines_with_deletions(tmp_path):
    synced_workspace(tmp_path)

    async def journey(app, pilot):
        await choose(app, pilot, "Sync changes")
        request = await wait_prompt(app, pilot, "1 create")
        assert request.prompt.kind == "review" and request.prompt.selected == 0
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Sync finished: 1 of 1 changes succeeded.")
        with open_store(tmp_path) as store:
            item = store.items()[0]
            from dataclasses import replace

            store.save_item(replace(item, review_status="removed", revision=item.revision + 1), item.revision)
        await choose(app, pilot, "Sync changes")
        request = await wait_prompt(app, pilot, "1 delete")
        assert request.prompt.selected == 1  # With a deletion, Enter must not send.
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Cancelled — nothing was sent to the calendar.")

    drive(tmp_path, journey)
    with closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
        assert len(provider.app_events(provider.calendars()[0])) == 1


@pytest.mark.parametrize("size", [(80, 24), (60, 20)])
def test_large_sync_preview_is_fully_reachable_with_summary_and_buttons_pinned(tmp_path, size):
    synced_workspace(tmp_path, count=60)

    async def journey(app, pilot):
        await choose(app, pilot, "Sync changes")
        await wait_prompt(app, pilot, "60 create")
        pane = app.query_one(PromptPane)
        body = app.query_one("#review-body", VerticalScroll)
        submit = app.query_one("#submit", Button)
        await wait_for(
            pilot,
            lambda: body.max_scroll_y > 40 and submit.region.bottom <= app.size.height,
            "the preview to be laid out",
        )
        assert body.max_scroll_y > 40  # The whole preview, not just the last lines, lives here.
        assert submit.region.bottom <= app.size.height
        assert pane.region.y <= 5  # The target/summary header is pinned at the top of the screen.
        text = str(app.query_one("#review-text", Static).render())
        assert text.count("CREATE:") == 60 and "SIMULATION ONLY" in text.splitlines()[0]
        await pilot.press("pagedown")
        assert body.scroll_y > 0
        await pilot.press("end")
        assert body.scroll_y == body.max_scroll_y
        await pilot.press("escape")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Cancelled — nothing was sent to the calendar.")

    drive(tmp_path, journey, size=size)
    with closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
        assert not provider.app_events(provider.calendars()[0])


def test_class_sessions_save_enter_default_in_the_interface(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        import_text(store, course, "Lecture times: T TR 13:30-15:15\nOffice hours: Wed 09:00-10:00")

    async def journey(app, pilot):
        await choose(app, pilot, "Class meetings")
        await wait_prompt(app, pilot, "Class schedule source")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Confirm semester start")
        await fill(app, pilot, answer="2026-09-01")
        await wait_prompt(app, pilot, "Confirm semester end")
        await fill(app, pilot, answer="2026-01-12")
        request = await wait_prompt(app, pilot, "Confirm semester end", error=True)
        assert "before the start 2026-09-01" in request.prompt.error
        await fill(app, pilot, answer="2026-09-03")
        await wait_prompt(app, pilot, "Confirm extra holidays")
        await fill(app, pilot, answer="-")
        for title in ("Confirm weekdays", "Confirm class start", "Confirm class end", "Class reminder"):
            await wait_prompt(app, pilot, title)
            await pilot.press("enter")
        request = await wait_prompt(app, pilot, "Save 2 class sessions?")
        assert request.prompt.selected == 0 and request.prompt.options[0] == "Save the shown sessions"
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Saved 2 class sessions (2 confirmed locally).")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert len(store.items()) == 2


def test_select_calendar_enter_selects_and_reports(tmp_path):
    workspace(tmp_path)

    async def journey(app, pilot):
        await choose(app, pilot, "Google Calendar")
        await wait_prompt(app, pilot, "Simulation connection")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Choose a calendar")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Select this target")
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Calendar selected: Simulated primary calendar")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert store.setting("target")["name"] == "Simulated primary calendar"


def test_more_course_actions_enter_performs_and_escape_changes_nothing(tmp_path):
    """Re-confirm, restore syllabus and delete course: Enter does what was chosen; Escape reports no change."""
    from dataclasses import replace

    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        add_manual(store, course, "Report", "2026-12-09", "10:00", reviewed=True)
        removed = import_text(store, course, "Final exam December 15, 2026", "old.txt")
        store.remove_source(store.preview_source_removal(removed.id))
        store.update_course(replace(course, timezone="America/Chicago"), course)

    async def more(app, pilot, action, title):
        await choose(app, pilot, "Courses")
        await wait_prompt(app, pilot, "Courses")
        await choose(app, pilot, "More course actions")
        await wait_prompt(app, pilot, "More course actions")
        await choose(app, pilot, action)
        if action == "Restore":
            await wait_prompt(app, pilot, "Removed syllabi")
            await pilot.press("enter")
        await wait_prompt(app, pilot, title)

    async def journey(app, pilot):
        await more(app, pilot, "Re-confirm", "Confirm these 1 items again")
        await pilot.press("escape")  # one step back: the More course actions menu, then Courses, then Home
        await wait_prompt(app, pilot, "More course actions")
        assert said(app, "Cancelled. Previously saved work is preserved. Back at the More course actions menu.")
        await escape_to_home(app, pilot)
        await more(app, pilot, "Re-confirm", "Confirm these 1 items again")
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Confirmed 1 items.")
        await more(app, pilot, "Restore", "Restore this syllabus")
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Syllabus old.txt restored: 1 suggestions returned")
        await more(app, pilot, "Delete this course", "Delete DEMO")
        await pilot.press("escape")
        await escape_to_home(app, pilot)
        with open_store(tmp_path) as store:
            assert [c.name for c in store.courses()] == ["DEMO"]
        await more(app, pilot, "Delete this course", "Delete DEMO")
        await pilot.press("enter")  # Enter keeps the course
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Course kept — nothing was deleted.")
        with open_store(tmp_path) as store:
            assert [c.name for c in store.courses()] == ["DEMO"]
        await more(app, pilot, "Delete this course", "Delete DEMO")
        await choose(app, pilot, "Delete DEMO")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Course DEMO deleted: 1 saved items removed")
        with open_store(tmp_path) as store:
            assert store.courses() == []
        await more(app, pilot, "Restore a deleted course", "Deleted courses")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Restore DEMO")
        await pilot.press("enter")  # Enter restores
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Course DEMO restored: 1 items returned as drafts")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert [c.name for c in store.courses()] == ["DEMO"]
