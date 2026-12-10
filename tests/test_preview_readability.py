"""Plain Sync preview keeps description indentation and shows a line diff; practice results never say Google (#163)."""

from dataclasses import replace

import pytest

from plain import Pick, run_plain
from syllabus_app.application import add_manual
from syllabus_app.domain import Course
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.sync import select_target


@pytest.fixture
def ws(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    provider = SimulatedProvider(tmp_path / "remote.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    select_target(store, provider, "primary")
    yield store, provider, course
    provider.close()
    store.close()


def test_create_preview_indents_every_description_line(ws):
    store, provider, course = ws
    add_manual(store, course, "Report", "2026-12-09", "15:00", tags=("lab",), reviewed=True)
    out = run_plain(store, [Pick("Sync"), "n", Pick("Quit")], provider)
    lines = out.splitlines()
    assert "    Status: Not done" in lines and "    Tags: lab" in lines
    assert not any(line.startswith(("Status:", "Tags:")) for line in lines)


def test_update_preview_shows_field_changes_and_a_description_line_diff(ws):
    store, provider, course = ws
    item = add_manual(store, course, "Report", "2026-12-09", "15:00", tags=("lab",), reviewed=True)
    run_plain(store, [Pick("Sync"), "", Pick("Quit")], provider)
    changed = replace(item, title="Report v2", tags=("lab", "graded"), revision=item.revision + 1)
    store.save_item(changed, item.revision)
    out = run_plain(store, [Pick("Sync"), "n", Pick("Quit")], provider)
    assert "    Changed Title: [DEMO] Report  ->  [DEMO] Report v2" in out
    assert "    Changed description:\n      - Tags: lab\n      + Tags: lab, graded" in out
    assert "Status: Not done  ->" not in out  # unchanged lines are not repeated


def test_practice_results_name_the_practice_calendar_not_google(ws):
    store, provider, course = ws
    add_manual(store, course, "Report", "2026-12-09", "15:00", reviewed=True)
    out = run_plain(store, [Pick("Sync"), "", Pick("Quit")], provider)
    assert "Created in the practice calendar." in out and "in Google" not in out
