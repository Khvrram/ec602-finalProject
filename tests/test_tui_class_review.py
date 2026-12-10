"""The interface shares the class-review changes: DST dates are named and skippable, dated rows skip weekdays (#105)."""

from contextlib import closing

from syllabus_app.application import import_text
from syllabus_app.domain import Course
from syllabus_app.store import Store
from test_tui import choose, fill, wait_prompt
from test_tui_actions import drive, open_store, said

DATED = "Course schedule\n2026-09-01 | Intro | 13:00-14:00\n2026-09-03 | Basics | 13:00-14:00\n2026-09-08 | Loops | 13:00-14:00"


def workspace_for(tmp_path, term, year, text):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", term, year, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        import_text(store, course, text)


def test_dst_gap_is_named_and_enter_skips_only_that_date(tmp_path):
    workspace_for(tmp_path, "Spring", 2027, "Lecture times: Sun 02:30-03:30")

    async def journey(app, pilot):
        await choose(app, pilot, "Class meetings")
        await wait_prompt(app, pilot, "Class schedule source")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Confirm semester start")
        await fill(app, pilot, answer="2027-03-07")
        await wait_prompt(app, pilot, "Confirm semester end")
        await fill(app, pilot, answer="2027-03-21")
        await wait_prompt(app, pilot, "Confirm extra holidays")
        await fill(app, pilot, answer="-")
        for title in ("Confirm weekdays", "Confirm class start", "Confirm class end", "Class reminder"):
            await wait_prompt(app, pilot, title)
            await pilot.press("enter")
        request = await wait_prompt(app, pilot, "Skip 2027-03-14")
        assert request.prompt.options == ("Skip 2027-03-14", "Stop reviewing") and request.prompt.selected == 0
        assert said(app, "The class on 2027-03-14 at 02:30-03:30 cannot be scheduled")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Save 2 class sessions?")
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert [i.day for i in store.items()] == ["2027-03-07", "2027-03-21"]


def test_dated_rows_are_not_asked_for_weekdays_and_dropped_rows_are_counted(tmp_path):
    workspace_for(tmp_path, "Fall", 2026, DATED)

    async def journey(app, pilot):
        await choose(app, pilot, "Class meetings")
        await wait_prompt(app, pilot, "Class schedule source")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Confirm semester start")
        await fill(app, pilot, answer="2026-09-01")
        await wait_prompt(app, pilot, "Confirm semester end")
        await fill(app, pilot, answer="2026-09-05")
        await wait_prompt(app, pilot, "Confirm extra holidays")
        await fill(app, pilot, answer="2026-09-03")
        request = await wait_prompt(app, pilot, "Class reminder")  # no weekday or time prompt in between
        assert request.prompt.kind == "input"
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Save 1 class session?")
        assert said(
            app, "Not added: 1 dated row(s) fall outside 2026-09-01 to 2026-09-05 and 1 inside it were excluded"
        )
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert [i.day for i in store.items()] == ["2026-09-01"]
