"""Times are checked where they are typed: end after start, no daylight-saving gap or repeat (#155, #156)."""

import pytest

from plain import Pick, run_plain
from syllabus_app.application import add_manual, import_text
from syllabus_app.domain import Course
from syllabus_app.store import Store
from test_class_review_prompts import open_review
from test_tui import choose, fill, wait_prompt
from test_tui_actions import drive, open_store, said
from test_tui_class_review import workspace_for

GAP = "does not exist because of daylight saving time"
FOLD = "is ambiguous because of daylight saving time"


@pytest.fixture
def ws(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Spring", 2027, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    yield store, course
    store.close()


def manual(*answers):
    return [Pick("Import / Add work"), Pick("Add manually"), *answers, Pick("Quit")]


def test_plain_start_in_a_daylight_saving_gap_is_refused_at_the_start_prompt(ws):
    store, _ = ws
    out = run_plain(store, manual("Gap", "assignment", "2027-03-14", "02:30", "03:30", "-", "yes"))
    assert GAP in out and "Could not complete that step" not in out
    assert [(i.title, i.start) for i in store.items()] == [("Gap", "03:30")]


def test_plain_ambiguous_start_and_gap_end_are_refused_where_typed(ws):
    store, _ = ws
    out = run_plain(store, manual("Fold", "exam", "2026-11-01", "01:30", "00:30", "-", "yes"))
    assert FOLD in out and "Could not complete that step" not in out
    out = run_plain(store, manual("Late", "exam", "2027-03-14", "01:00", "02:30", "03:30", "yes"))
    assert GAP in out and {i.title: i.end for i in store.items()}["Late"] == "03:30"


def test_plain_end_not_after_start_is_still_refused_and_enter_defaults_still_work(ws):
    store, _ = ws
    out = run_plain(store, manual("Short", "assignment", "2027-03-15", "10:00", "09:00", "11:00", ""))
    assert "End must be later than the start on the same day" in out
    assert [(i.start, i.end) for i in store.items()] == [("10:00", "11:00")]


def test_plain_edit_work_refuses_a_gap_time_at_the_prompt(ws):
    store, course = ws
    add_manual(store, course, "Edit me", "2027-03-15", "10:00", "11:00", reviewed=True)
    answers = [Pick("Review"), Pick("Saved work"), Pick("Edit me"), Pick("Edit title"), "", "", "2027-03-14", "02:30"]
    out = run_plain(store, [*answers, "03:30", "-", "yes", Pick("Quit")])
    assert GAP in out and store.items()[0].start == "03:30"


def test_plain_class_end_before_start_is_refused_at_the_end_prompt(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    import_text(store, course, "Lecture times: T TR 13:30-15:15")
    try:
        answers = ["2026-09-01", "2026-09-10", "2026-09-03", "", "14:00", "13:00", "15:00", "15", "n"]
        out = run_plain(store, open_review(*answers))
    finally:
        store.close()
    assert "Class end 13:00 must be later than the class start 14:00 on the same day." in out
    assert "Could not complete that step" not in out and "Class sessions not saved" in out


def test_form_refuses_gap_and_fold_times_on_the_field(tmp_path):
    workspace_for(tmp_path, "Spring", 2027, "Nothing to import")

    async def journey(app, pilot):
        await pilot.press("enter")  # Add exam or special date
        await wait_prompt(app, pilot, "Add exam")
        await fill(app, pilot, title="Gap", day="2027-03-14", start="02:30")
        request = await wait_prompt(app, pilot, "Add exam", error=True)
        assert request.prompt.error_field == "start" and GAP in request.prompt.error
        await fill(app, pilot, start="01:00", end="02:30")
        request = await wait_prompt(app, pilot, "Add exam", error=True)
        assert request.prompt.error_field == "end" and GAP in request.prompt.error
        await fill(app, pilot, day="2026-11-01", start="01:30", end="")
        request = await wait_prompt(app, pilot, "Add exam", error=True)
        assert request.prompt.error_field == "start" and FOLD in request.prompt.error
        await fill(app, pilot, day="2027-03-15", start="03:00", end="04:00")
        await wait_prompt(app, pilot, home=True)

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert [(i.day, i.start, i.end) for i in store.items()] == [("2027-03-15", "03:00", "04:00")]


def test_class_review_end_before_start_is_refused_on_the_prompt(tmp_path):
    workspace_for(tmp_path, "Fall", 2026, "Lecture times: T TR 13:30-15:15")

    async def journey(app, pilot):
        await choose(app, pilot, "Class meetings")
        await wait_prompt(app, pilot, "Class schedule source")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Confirm semester start")
        await fill(app, pilot, answer="2026-09-01")
        await wait_prompt(app, pilot, "Confirm semester end")
        await fill(app, pilot, answer="2026-09-10")
        await wait_prompt(app, pilot, "Confirm extra holidays")
        await fill(app, pilot, answer="-")
        await wait_prompt(app, pilot, "Confirm weekdays")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Confirm class start")
        await fill(app, pilot, answer="14:00")
        await wait_prompt(app, pilot, "Confirm class end")
        await fill(app, pilot, answer="13:00")
        request = await wait_prompt(app, pilot, "Confirm class end", error=True)
        assert "must be later than the class start 14:00" in request.prompt.error
        await fill(app, pilot, answer="15:00")
        await wait_prompt(app, pilot, "Class reminder")
        await pilot.press("escape", "escape", "escape", "escape", "escape", "escape", "escape", "escape")
        await wait_prompt(app, pilot, home=True)
        assert not said(app, "Could not complete that step")

    drive(tmp_path, journey)
