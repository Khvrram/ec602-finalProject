"""Deleting a course is undoable: restore returns exactly what the deletion changed and nothing else."""

from contextlib import closing

import pytest

from syllabus_app.application import add_manual, import_text
from syllabus_app.domain import Course, revise
from syllabus_app.store import StaleState, Store

SYLLABUS = "Lecture times: T TR 13:30-15:15\nFinal exam December 15, 2026\nMidterm October 20, 2026"


def seed(store: Store):
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    kept = add_manual(store, course, "Exam", "2026-12-15", "17:00", "18:00", "exam", reviewed=True)
    draft = add_manual(store, course, "Essay", "2026-12-17")
    earlier = add_manual(store, course, "Old task", "2026-12-18", "10:00", reviewed=True)
    store.save_item(
        revise(earlier, review_status="removed"), earlier.revision
    )  # removed on purpose, before the deletion
    import_text(store, course, SYLLABUS, "ec602_syl.pdf")
    return course, kept, draft, earlier


def state(store: Store, course: Course):
    items = sorted((i.title, i.review_status, i.revision) for i in store.items(course.id))
    suggestions = sorted(i.title for i in store.candidates(course.id))
    schedules = len(store.meeting_proposals(course.id))
    return items, suggestions, schedules


@pytest.fixture
def store(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as opened:
        yield opened


def test_delete_then_restore_returns_exactly_what_the_deletion_removed(store):
    course, kept, draft, earlier = seed(store)
    before = state(store, course)
    assert before[1] and before[2], "the fixture needs suggestions and an unreviewed schedule"
    store.delete_course(store.preview_course_deletion(course.id))
    assert store.courses() == [] and store.setting("course") is None
    assert state(store, course)[1:] == ([], 0)
    plan = store.preview_course_restore(course.id)
    assert sorted(i.title for i in plan.items) == ["Essay", "Exam"], "only work the deletion removed, not 'Old task'"
    assert len(plan.candidates) == len(before[1]) and plan.schedules == 1 and not plan.legacy
    store.restore_course(plan)
    assert [c.name for c in store.courses()] == ["DEMO"] and store.setting("course") == course.id
    after = state(store, course)
    assert after[1:] == before[1:], "suggestions and class schedules come back"
    statuses = {title: status for title, status, _ in after[0]}
    assert statuses == {"Exam": "draft", "Essay": "draft", "Old task": "removed"}
    assert store.deleted_courses() == [] and store.setting(f"deleted_course:{course.id}") is None
    with pytest.raises(ValueError):
        store.preview_course_restore(course.id)


def test_restore_survives_reopening_the_store(tmp_path):
    path = tmp_path / "work.sqlite3"
    with closing(Store(path)) as store:
        course, *_ = seed(store)
        store.delete_course(store.preview_course_deletion(course.id))
    with closing(Store(path)) as store:
        assert [c.name for c in store.deleted_courses()] == ["DEMO"]
        plan = store.preview_course_restore(course.id)
        assert len(plan.items) == 2 and len(plan.candidates) == 2
        store.restore_course(plan)
    with closing(Store(path)) as store:
        assert [c.name for c in store.courses()] == ["DEMO"]
        assert {i.title: i.review_status for i in store.items(course.id)} == {
            "Exam": "draft",
            "Essay": "draft",
            "Old task": "removed",
        }
        assert len(store.candidates(course.id)) == 2


def test_restore_keeps_an_existing_selection_and_refuses_a_duplicate_name(store):
    course, *_ = seed(store)
    store.delete_course(store.preview_course_deletion(course.id))
    other = Course.create("OTHER", "Fall", 2026, "UTC")
    store.add_course(other)
    store.set_setting("course", other.id)
    store.restore_course(store.preview_course_restore(course.id))
    assert store.setting("course") == other.id
    store.delete_course(store.preview_course_deletion(course.id))
    store.add_course(Course.create("demo", "fall", 2026, "UTC"))
    with pytest.raises(ValueError, match="already exists"):
        store.preview_course_restore(course.id)


def test_a_stale_restore_preview_is_rejected(store):
    course, *_ = seed(store)
    store.delete_course(store.preview_course_deletion(course.id))
    plan = store.preview_course_restore(course.id)
    store.restore_course(plan)
    with pytest.raises(StaleState):
        store.restore_course(plan)


def test_a_course_deleted_before_deletions_were_recorded_restores_only_the_course(store):
    course, *_ = seed(store)
    store.delete_course(store.preview_course_deletion(course.id))
    with store.db:
        store.db.execute("DELETE FROM settings WHERE key=?", (f"deleted_course:{course.id}",))
    plan = store.preview_course_restore(course.id)
    assert plan.legacy and not plan.items and not plan.candidates
    store.restore_course(plan)
    assert [c.name for c in store.courses()] == ["DEMO"]
    assert all(i.review_status == "removed" for i in store.items(course.id))
