"""Esc steps back one prompt, a dropdown closes before the form does, and a field can be emptied on purpose (#107)."""

from contextlib import closing

import pytest
from textual.widgets import Input, Select

from plain import Pick, run_plain
from syllabus_app.application import import_text
from syllabus_app.domain import Course
from syllabus_app.store import Store
from test_tui import choose, escape_to_home, fill, wait_prompt, workspace
from test_tui_actions import drive, open_store, said


def test_esc_steps_back_through_a_chained_course_form_one_prompt_at_a_time(tmp_path):
    workspace(tmp_path)

    async def journey(app, pilot):
        await choose(app, pilot, "Courses / colors")
        await wait_prompt(app, pilot, "Courses")
        await choose(app, pilot, "Create course")
        await wait_prompt(app, pilot, "Course name/code")
        await fill(app, pilot, answer="NEWCO")
        await wait_prompt(app, pilot, "Term")
        await fill(app, pilot, answer="Spring")
        request = await wait_prompt(app, pilot, "Course year")
        assert "Esc steps back" in request.prompt.hint
        await pilot.press("escape")  # back to Term, still holding what was typed
        request = await wait_prompt(app, pilot, "Term")
        assert request.prompt.value == "Spring"
        await pilot.press("escape")  # back to the name
        request = await wait_prompt(app, pilot, "Course name/code")
        assert request.prompt.value == "NEWCO"
        await pilot.press("escape")  # nothing earlier: back to the Courses menu, not Home
        await wait_prompt(app, pilot, "Courses")
        assert said(app, "Back at the Courses menu.")
        await pilot.press("escape")
        await wait_prompt(app, pilot, home=True)

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert [c.name for c in store.courses()] == ["DEMO"]


def test_an_answer_changed_after_stepping_back_is_the_one_used(tmp_path):
    workspace(tmp_path)

    async def journey(app, pilot):
        await choose(app, pilot, "Courses / colors")
        await wait_prompt(app, pilot, "Courses")
        await choose(app, pilot, "Create course")
        await wait_prompt(app, pilot, "Course name/code")
        await fill(app, pilot, answer="NEWCO")
        await wait_prompt(app, pilot, "Term")
        await fill(app, pilot, answer="Spring")
        await wait_prompt(app, pilot, "Course year")
        await pilot.press("escape")
        await wait_prompt(app, pilot, "Term")
        await fill(app, pilot, answer="Winter")
        await wait_prompt(app, pilot, "Course year")
        await fill(app, pilot, answer="2027")
        await wait_prompt(app, pilot, "IANA time zone")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Save this course")
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        course = store.course(store.setting("course"))
        assert (course.name, course.term, course.year) == ("NEWCO", "Winter", 2027)


def test_an_emptied_field_means_blank_not_the_default_when_the_prompt_allows_it(tmp_path):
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
        await fill(app, pilot, answer="2026-09-10")
        await wait_prompt(app, pilot, "Confirm extra holidays")
        await fill(app, pilot, answer="2026-09-03")
        await wait_prompt(app, pilot, "Confirm weekdays")
        await pilot.press("escape")  # back to the holidays, prefilled with the answer already given
        request = await wait_prompt(app, pilot, "Confirm extra holidays")
        assert request.prompt.value == "2026-09-03" and "clear the field to leave it blank" in request.prompt.hint
        await fill(app, pilot, answer="")  # emptied on purpose: no holidays, not "keep 2026-09-03"
        for title in ("Confirm weekdays", "Confirm class start", "Confirm class end", "Class reminder"):
            await wait_prompt(app, pilot, title)
            await pilot.press("enter")
        request = await wait_prompt(app, pilot, "Save 4 class sessions?")
        assert request.prompt.options[0] == "Save the shown sessions"
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert [i.day for i in store.items()] == ["2026-09-01", "2026-09-03", "2026-09-08", "2026-09-10"]


def test_the_first_esc_on_an_open_dropdown_closes_only_the_dropdown(tmp_path):
    workspace(tmp_path)

    async def journey(app, pilot):
        await pilot.press("enter")  # Home: Add exam or special date
        request = await wait_prompt(app, pilot, "Add exam")
        assert "Esc closes an open dropdown first" in request.prompt.hint
        select = app.query_one("#kind", Select)
        select.focus()
        await pilot.press("enter")
        await pilot.pause()
        assert select.expanded
        app.query_one("#title", Input).value = "Midterm 1"
        await pilot.press("escape")
        await pilot.pause()
        assert not select.expanded, "the first Esc closes the dropdown"
        assert app.active_request is request and request.answer is None, "the form is still open"
        assert app.query_one("#title", Input).value == "Midterm 1" and select.value == "exam"
        assert "Press Esc again" not in str(app.query_one("#validation").render())
        await pilot.press("escape")  # now the form itself: typed text asks before it is discarded
        await pilot.pause()
        assert "Press Esc again" in str(app.query_one("#validation").render())
        await pilot.press("escape")
        await wait_prompt(app, pilot, home=True)

    drive(tmp_path, journey)


@pytest.fixture
def local(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        yield store, course


def test_plain_back_steps_through_course_editing_and_keeps_earlier_answers(local):
    store, course = local
    # /back at the time-zone prompt returns to the year (its answer kept as the default), then the edit continues.
    out = run_plain(
        store,
        [
            Pick("Courses"),
            Pick("Edit selected course"),
            "RENAMED",
            "",
            "2027",
            "/back",
            "2028",
            "",
            "",
            "",
            "",
            "",
            "yes",
            Pick("Quit"),
        ],
    )
    saved = store.course(course.id)
    assert (saved.name, saved.year) == ("RENAMED", 2028)
    assert "Year [2027]: " in out and "Course saved." in out


def test_plain_dates_back_up_from_the_end_time_to_the_start_time(local):
    store, _ = local
    out = run_plain(
        store,
        [
            Pick("Import / Add work"),
            Pick("Add manually"),
            "Report",
            "assignment",
            "2026-12-09",
            "09:00",
            "/back",
            "10:00",
            "11:00",
            "yes",
            Pick("Quit"),
        ],
    )
    item = store.items()[0]
    assert (item.start, item.end) == ("10:00", "11:00") and "Start HH:MM (use - for all-day) [09:00]" in out
    run_plain(
        store, [Pick("Import / Add work"), Pick("Add manually"), "Undated", "assignment", "-", "yes", Pick("Quit")]
    )
    assert [i.day for i in store.items() if i.title == "Undated"] == [None]


def test_plain_back_at_the_first_question_returns_to_the_menu_that_opened_the_form(local):
    store, _ = local
    out = run_plain(
        store,
        [
            Pick("Import / Add work"),
            Pick("Add manually"),
            "/back",
            Pick("Paste"),
            "Quiz due Oct 5, 2026",
            ".",
            Pick("Quit"),
        ],
    )
    assert "Back at the Import / Add work menu." in out and "Read 1 page." in out
    assert not [i for i in store.items() if i.title == "Quiz"]


def test_the_interface_escape_chain_is_documented_in_the_hints(tmp_path):
    workspace(tmp_path)

    async def journey(app, pilot):
        await choose(app, pilot, "Courses / colors")
        await wait_prompt(app, pilot, "Courses")
        await choose(app, pilot, "Edit selected course")
        request = await wait_prompt(app, pilot, "Name/code")
        assert request.prompt.value == "DEMO" and "Enter keeps the suggested value" in request.prompt.hint
        await escape_to_home(app, pilot)

    drive(tmp_path, journey)
