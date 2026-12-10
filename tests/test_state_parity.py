"""The same intent ends in the same state in plain and interactive mode (#96, #75)."""

import asyncio
from contextlib import closing
from pathlib import Path

import pytest

from syllabus_app.application import add_manual
from syllabus_app.domain import Course
from syllabus_app.store import Store
from syllabus_app.tui import CalendarApp
from syllabus_app.work_rules import duplicate_of, keep_state, saved_form, toggled_done
from plain import Pick, run_plain
from test_tui import choose, fill, quit_app, wait_prompt


def seed(path: Path, *, confirmed: bool, dated: bool = True) -> str:
    path.mkdir()
    with closing(Store(path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        if dated:
            return add_manual(store, course, "Report", "2026-12-20", "10:00", reviewed=confirmed).id
        return add_manual(store, course, "Report").id


def plain(path: Path, answers: list[str | Pick]) -> None:
    with closing(Store(path / "work.sqlite3")) as store:
        run_plain(store, answers)


REVIEW, SAVED_WORK, QUIT = Pick("Review"), Pick("Saved work"), Pick("Quit")
FIRST_ITEM = Pick("[DEMO/")  # the only saved item


def state(path: Path, item_id: str | None = None) -> list[tuple]:
    with closing(Store(path / "work.sqlite3")) as store:
        return sorted(
            (i.title, i.day, i.start, i.review_status, i.date_status, i.done, i.revision)
            for i in store.items()
            if item_id is None or i.id == item_id
        )


def interactive(path: Path, journey) -> None:
    async def main():
        app = CalendarApp(path, simulate=True)
        async with app.run_test(size=(100, 38)) as pilot:
            await wait_prompt(app, pilot, home=True)
            await journey(app, pilot)
            await quit_app(app, pilot)

    asyncio.run(main())


async def open_item(app, pilot):
    await choose(app, pilot, "My work")
    await wait_prompt(app, pilot, "Choose work")
    await pilot.press("enter")
    await wait_prompt(app, pilot, "Work actions")


@pytest.mark.parametrize("confirmed", [False, True], ids=["dated-draft", "confirmed"])
def test_mark_done_ends_in_the_same_state(tmp_path, confirmed):
    a, b = tmp_path / "plain", tmp_path / "ui"
    seed(a, confirmed=confirmed)
    seed(b, confirmed=confirmed)
    plain(a, [REVIEW, SAVED_WORK, FIRST_ITEM, Pick("Mark done"), "", QUIT])

    async def journey(app, pilot):
        await open_item(app, pilot)
        await choose(app, pilot, "Mark done")
        await wait_prompt(app, pilot, "Mark done:")
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)

    interactive(b, journey)
    expected = "confirmed" if confirmed else "draft"
    assert state(a)[0][3] == expected and state(a)[0][5] is True
    assert state(a)[0][3:] == state(b)[0][3:]  # Same review state, date state, done flag and revision.


@pytest.mark.parametrize("confirmed", [False, True], ids=["dated-draft", "confirmed"])
def test_title_edit_of_dated_work_ends_in_the_same_state(tmp_path, confirmed):
    a, b = tmp_path / "plain", tmp_path / "ui"
    seed(a, confirmed=confirmed)
    seed(b, confirmed=confirmed)
    plain(a, [REVIEW, SAVED_WORK, FIRST_ITEM, Pick("Edit title"), "Renamed", "", "", "", "", "", QUIT])

    async def journey(app, pilot):
        await open_item(app, pilot)
        await choose(app, pilot, "Custom / fix")
        await wait_prompt(app, pilot, "Edit work")
        await fill(app, pilot, title="Renamed")
        await wait_prompt(app, pilot, home=True)

    interactive(b, journey)
    assert state(a) == state(b) and state(a)[0][:4] == ("Renamed", "2026-12-20", "10:00", "confirmed")


def test_dated_manual_add_ends_in_the_same_state(tmp_path):
    a, b = tmp_path / "plain", tmp_path / "ui"
    seed(a, confirmed=True, dated=False)
    seed(b, confirmed=True, dated=False)
    plain(a, [Pick("Import / Add work"), Pick("Add manually"), "Exam 2", "exam", "2026-12-21", "09:00", "", "", QUIT])

    async def journey(app, pilot):
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Add exam")
        await fill(app, pilot, title="Exam 2", day="2026-12-21", start="09:00")
        await wait_prompt(app, pilot, home=True)

    interactive(b, journey)
    assert state(a) == state(b)
    assert [s[:4] for s in state(a)][0] == ("Exam 2", "2026-12-21", "09:00", "confirmed")


def test_undated_edit_stays_a_draft_in_both(tmp_path):
    a, b = tmp_path / "plain", tmp_path / "ui"
    seed(a, confirmed=False, dated=False)
    seed(b, confirmed=False, dated=False)
    plain(a, [REVIEW, SAVED_WORK, FIRST_ITEM, Pick("Edit title"), "Renamed", "", "", "", QUIT])

    async def journey(app, pilot):
        await open_item(app, pilot)
        await choose(app, pilot, "Custom / fix")
        await wait_prompt(app, pilot, "Edit work")
        await fill(app, pilot, title="Renamed")
        await wait_prompt(app, pilot, home=True)

    interactive(b, journey)
    assert state(a) == state(b) and state(a)[0][3] == "draft"


def test_rules_unit(tmp_path):
    with closing(Store(tmp_path / "w.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        draft = add_manual(store, course, "Report", "2026-12-20", "10:00")
        # Toggling completion never confirms a draft and never un-confirms confirmed work.
        assert toggled_done(store, draft, course).review_status == "draft" and toggled_done(store, draft, course).done
        confirmed = saved_form(store, draft, course, title="Report")
        assert confirmed.review_status == "confirmed" and confirmed.date_status == "resolved"
        assert toggled_done(store, confirmed, course).review_status == "confirmed"
        assert keep_state(store, confirmed, course, important=True).review_status == "confirmed"
        undated = saved_form(store, confirmed, course, day=None, start=None, end=None, all_day=True)
        assert undated.review_status == "draft" and undated.date_status == "needs_date"
        assert duplicate_of([confirmed], "report", "2026-12-20", "10:00") == confirmed
        assert duplicate_of([confirmed], "report", "2026-12-21", "10:00") is None
        assert duplicate_of([confirmed], "report", None, None) is None
