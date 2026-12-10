"""Store-level rules: course edits, unreadable records, deletion, locking and migration."""

from contextlib import closing
from dataclasses import replace

import pytest

from syllabus_app.application import add_manual, reconfirm_work, reconfirmable
from syllabus_app.domain import Course
from syllabus_app.store import Store
from syllabus_app.terminal import Terminal


@pytest.fixture
def workspace(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        yield store, course


def run_plain(store, answers):
    output, entries = [], iter(answers)
    Terminal(store, None, read=lambda prompt: (output.append(prompt), next(entries))[1], write=output.append).run()
    return "\n".join(output)


def confirmed_work(store, course):
    items = {
        "timed": add_manual(store, course, "Exam", "2026-12-15", "17:00", "18:00", "exam", reviewed=True),
        "point": add_manual(store, course, "Report", "2026-12-16", "09:00", reviewed=True),
        "allday": add_manual(store, course, "Essay", "2026-12-17", reviewed=True),
        "explicit": add_manual(store, course, "Quiz", "2026-12-18", "10:00", reviewed=True, reminder_minutes=30),
        "done": add_manual(store, course, "Done task", "2026-12-19", "10:00", reviewed=True, done=True),
    }
    return items


def snapshot(store):
    return {i.id: (i.revision, i.review_status) for i in store.items()}


def test_saving_an_unchanged_course_changes_nothing(workspace):
    store, course = workspace
    confirmed_work(store, course)
    before = snapshot(store)
    assert store.update_course(course, course) == 0
    assert snapshot(store) == before


@pytest.mark.parametrize("change", [{"color": "9"}, {"name": "DEMO renamed"}, {"term": "Spring"}, {"year": 2027}])
def test_presentation_changes_keep_work_confirmed(workspace, change):
    store, course = workspace
    confirmed_work(store, course)
    before = snapshot(store)
    assert store.update_course(replace(course, **change), course) == 0
    assert snapshot(store) == before


def test_timezone_change_returns_only_timed_work_to_review(workspace):
    store, course = workspace
    items = confirmed_work(store, course)
    demoted = store.update_course(replace(course, timezone="America/Los_Angeles"), course)
    status = {name: store.item(item.id).review_status for name, item in items.items()}
    # A done item has no alarm but its start instant still moved.
    assert status == {"timed": "draft", "point": "draft", "allday": "confirmed", "explicit": "draft", "done": "draft"}
    assert demoted == 4


def test_reminder_default_change_only_affects_work_using_the_default(workspace):
    store, course = workspace
    items = confirmed_work(store, course)
    assert store.update_course(replace(course, timed_reminder_minutes=60), course) == 2
    status = {name: store.item(item.id).review_status for name, item in items.items()}
    # The explicit reminder, the all-day item and the done item (no alarm) are unaffected.
    assert status == {"timed": "draft", "point": "draft", "allday": "confirmed", "explicit": "confirmed", "done": "confirmed"}


def test_point_deadline_length_affects_only_work_without_an_end(workspace):
    store, course = workspace
    items = confirmed_work(store, course)
    assert store.update_course(replace(course, point_minutes=30), course) == 3
    assert store.item(items["point"].id).review_status == "draft"
    assert store.item(items["timed"].id).review_status == "confirmed"


def test_reconfirm_restores_confirmed_work_with_unchanged_dates(workspace):
    store, course = workspace
    items = confirmed_work(store, course)
    changed = replace(course, timezone="America/Chicago")
    store.update_course(changed, course)
    waiting = reconfirmable(store, changed)
    assert len(waiting) == 4
    approved, skipped = reconfirm_work(store, changed, waiting)
    assert len(approved) == 4 and not skipped and not reconfirmable(store, changed)
    again = store.item(items["timed"].id)
    assert (again.review_status, again.day, again.start) == ("confirmed", "2026-12-15", "17:00")


def test_edit_course_with_enter_through_every_prompt_reports_no_changes(workspace):
    store, course = workspace
    before = snapshot(confirmed_work(store, course) and store)
    # Courses > Edit selected course; Enter accepts all eight defaults; the all-day question defaults to yes.
    transcript = run_plain(store, ["1", "3", "", "", "", "", "", "", "", "", "8"])
    assert "No changes." in transcript
    assert snapshot(store) == before
    assert store.course(course.id) == course


def test_edit_course_timezone_reports_how_many_items_returned_to_review(workspace):
    store, course = workspace
    confirmed_work(store, course)
    transcript = run_plain(store, ["1", "3", "", "", "", "America/Chicago", "", "", "", "", "yes", "8"])
    assert "4 confirmed items moved back to draft" in transcript
    assert store.course(course.id).timezone == "America/Chicago"
