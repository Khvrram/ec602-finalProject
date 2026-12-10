"""Sync says what it leaves out because it still needs review, and where to review it (#49)."""

import pytest

from plain import Pick, run_plain
from syllabus_app.application import add_manual, import_text
from syllabus_app.domain import Course, confirm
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


def test_nothing_waiting_adds_no_line(ws):
    store, provider, _ = ws
    out = run_plain(store, [Pick("Sync"), Pick("Quit")], provider)
    assert "No approved changes." in out and "Not sent until you review" not in out


def test_empty_sync_counts_drafts_missing_dates_and_suggestions_with_where_to_review(ws):
    store, provider, course = ws
    add_manual(store, course, "Dated draft", "2026-12-09", "15:00")
    add_manual(store, course, "Undated draft", None, None)
    import_text(store, course, "Homework 4 due Oct 7, 2026.\nQuiz 2 due Oct 9, 2026.", "notes")
    out = run_plain(store, [Pick("Sync"), Pick("Quit")], provider)
    assert "No approved changes." in out
    assert (
        "Not sent until you review and confirm them: 1 dated draft(s) and 1 item(s) missing a date in Review > Saved work"
        in out
    )
    assert "2 import suggestion(s) in Review > Import proposals" in out


def test_waiting_line_is_also_shown_before_approving_other_changes(ws):
    store, provider, course = ws
    ready = add_manual(store, course, "Ready", "2026-12-10", "10:00")
    store.save_item(confirm(ready, course), ready.revision)
    add_manual(store, course, "Still a draft", "2026-12-11", None)
    out = run_plain(store, [Pick("Sync"), "no", Pick("Quit")], provider)
    assert "TOTAL: 1 create" in out
    assert "Not sent until you review and confirm them: 1 dated draft(s) in Review > Saved work." in out


def test_deleted_courses_are_not_counted(ws):
    store, provider, course = ws
    add_manual(store, course, "Draft", "2026-12-09", None)
    store.delete_course(store.preview_course_deletion(course.id))
    out = run_plain(store, [Pick("Sync"), Pick("Quit")], provider)
    assert "Not sent until you review" not in out


def test_tui_names_its_own_review_screens(tmp_path):
    from contextlib import closing

    from test_tui import workspace
    from test_tui_actions import drive, said
    from test_tui import choose, wait_prompt

    course = workspace(tmp_path)
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        add_manual(store, course, "Dated draft", "2026-12-09", "15:00")
        with closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
            select_target(store, provider, "primary")

    async def journey(app, pilot):
        await choose(app, pilot, "Sync changes")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "No approved changes.")
        assert said(app, "Not sent until you review and confirm them: 1 dated draft(s) in My work / edit dates.")

    drive(tmp_path, journey)
