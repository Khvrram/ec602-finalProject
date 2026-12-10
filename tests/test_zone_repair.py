"""Courses > More course actions > Repair a course whose time zone cannot be read, in both interfaces."""

import json
from contextlib import closing

from textual.widgets import Input

from plain import Pick, run_plain
from syllabus_app.domain import Course
from syllabus_app.store import Store
from test_tui import choose, wait_prompt
from test_tui_actions import drive, open_store, said


def damaged_workspace(path):
    """A saved course whose time zone is not a real zone: the app skips it until it is repaired."""
    with closing(Store(path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        record = json.loads(store.db.execute("SELECT data FROM courses WHERE id=?", (course.id,)).fetchone()[0])
        record["timezone"] = "Mars/Olympus"
        with store.db:
            store.db.execute("UPDATE courses SET data=? WHERE id=?", (json.dumps(record), course.id))
    return course


def test_plain_repair_replaces_only_the_zone(tmp_path):
    course = damaged_workspace(tmp_path)
    with open_store(tmp_path) as store:
        steps = [
            Pick("Courses"),
            Pick("More course actions"),
            Pick("Repair a course"),
            "1",
            "Europe/Paris",
            Pick("Quit"),
        ]
        out = run_plain(store, steps)
        assert "DEMO can be read again with time zone Europe/Paris" in out
        assert store.course(course.id).timezone == "Europe/Paris"
        assert store.course(course.id).name == "DEMO"


def test_plain_repair_rejects_a_bad_zone_and_changes_nothing(tmp_path):
    course = damaged_workspace(tmp_path)
    with open_store(tmp_path) as store:
        steps = [
            Pick("Courses"),
            Pick("More course actions"),
            Pick("Repair a course"),
            "1",
            "Nowhere/Land",
            "/back",
            "/back",
            "/back",
            Pick("Quit"),
        ]
        run_plain(store, steps)
        store.courses()
        assert (("course", course.id)) in store.unreadable


def test_plain_repair_with_nothing_to_repair_says_so(tmp_path):
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    with open_store(tmp_path) as store:
        store.add_course(course)
        out = run_plain(store, [Pick("Courses"), Pick("More course actions"), Pick("Repair a course"), Pick("Quit")])
    assert "Every saved course can be read, so there is nothing to repair. Nothing was changed." in out


def test_tui_repair_replaces_only_the_zone(tmp_path):
    course = damaged_workspace(tmp_path)

    async def journey(app, pilot):
        await choose(app, pilot, "Courses")
        await wait_prompt(app, pilot, "Courses")
        await choose(app, pilot, "More course actions")
        await wait_prompt(app, pilot, "More course actions")
        await choose(app, pilot, "Repair a course")
        await wait_prompt(app, pilot, "could not be read")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "IANA time zone")
        app.query_one("#answer", Input).value = "Europe/Paris"
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "DEMO can be read again with time zone Europe/Paris")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert store.course(course.id).timezone == "Europe/Paris"
