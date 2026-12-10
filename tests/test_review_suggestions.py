"""Suggested defaults must preserve task identity, corrections and ambiguous work."""

from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from syllabus_app.application import (
    accept_corrected_proposal,
    add_manual,
    import_text,
    merge_candidate,
    suggested_matches,
    suggested_merge,
)
from syllabus_app.domain import Course, WorkItem, confirm, new_id
from syllabus_app.store import StaleState, Store


@pytest.mark.parametrize(
    "left,right,expected",
    [
        ("Exam 1", "Midterm 1", True),
        ("Exam #1", "Examination 1", True),
        ("Final exam", "Final", True),
        ("Exam 1", "Exam 2", False),
        ("Midterm exam", "Final exam", False),
        ("Exam 1 practice", "Exam 1", False),
        ("Final presentation", "Final exam", False),
        ("Final exam 1", "Exam 1", False),
    ],
)
def test_exam_aliases_do_not_combine_different_assessments(left, right, expected):
    course = new_id()
    old = WorkItem(new_id(), course, left, kind="exam")
    candidate = WorkItem(new_id(), course, right, kind="exam")
    assert bool(suggested_matches(candidate, [old])) is expected


def test_suggestion_preserves_saved_dates_and_organization(tmp_path: Path) -> None:
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "UTC")
        store.add_course(course)
        saved = add_manual(
            store,
            course,
            "Exam 1",
            "2026-12-15",
            "17:00",
            kind="exam",
            important=True,
            tags=("fixed",),
            done=True,
            reminder_minutes=60,
            reviewed=True,
        )
        import_text(store, course, "Midterm 1 on December 16, 2026 at 18:00.")
        candidate = store.candidates(course.id)[0]
        suggestion = suggested_merge(candidate, store.items())
        assert suggestion and suggestion.target.id == saved.id and not suggestion.accept_date
        merged = merge_candidate(store, candidate, suggestion.target, suggestion.accept_date)
        assert (merged.id, merged.day, merged.start, merged.title, merged.tags, merged.important, merged.done) == (
            saved.id,
            "2026-12-15",
            "17:00",
            "Exam 1",
            ("fixed",),
            True,
            True,
        )
        assert merged.review_status == "draft" and merged.reminder_minutes == 60
        assert len(store.items()) == 1 and not store.candidates(course.id)
        assert len(merged.evidence) == 2


def test_missing_date_can_be_filled_but_ambiguous_matches_cannot() -> None:
    course = new_id()
    old = WorkItem(new_id(), course, "Exam 1", kind="exam")
    candidate = replace(old, id=new_id(), title="Midterm 1", day="2026-12-18", date_status="resolved")
    suggestion = suggested_merge(candidate, [old])
    assert suggestion and suggestion.accept_date
    ambiguous = replace(candidate, day=None, date_status="needs_date")
    suggestion = suggested_merge(ambiguous, [old])
    assert suggestion and not suggestion.accept_date
    assert suggested_merge(candidate, [old, replace(old, id=new_id())]) is None
    assert suggested_merge(candidate, [replace(old, review_status="removed")]) is None
    assert suggested_merge(candidate, [replace(old, course_id=new_id())]) is None


def test_generic_exam_on_a_new_day_requires_a_decision() -> None:
    old = WorkItem(new_id(), new_id(), "Exam", kind="exam", day="2026-11-01", date_status="resolved")
    new = replace(old, id=new_id(), day="2026-12-01")
    assert suggested_matches(new, [old]) == [old]
    assert suggested_merge(new, [old]) is None


def test_reviewed_manual_creation_validates_before_saving(tmp_path: Path) -> None:
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Spring", 2026, "America/New_York")
        store.add_course(course)
        with pytest.raises(ValueError):
            add_manual(store, course, "Bad DST time", "2026-03-08", "02:30", reviewed=True)
        assert not store.items() and not store.candidates(course.id)
        item = add_manual(store, course, "Exam", "2026-03-09", "14:00", "16:00", "exam", reviewed=True)
        assert item.revision == 1 and item.review_status == "confirmed"
        undated = add_manual(store, course, "TBA", reviewed=True)
        assert undated.review_status == "draft" and undated.day is None


def test_numbered_midterms_survive_extraction_as_distinct_work(tmp_path: Path) -> None:
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "UTC")
        store.add_course(course)
        import_text(store, course, "Midterm 1 on December 15, 2026.\nMidterm 2 on December 20, 2026.")
        items = store.candidates(course.id)
        assert {(item.title, item.day) for item in items} == {("Midterm 1", "2026-12-15"), ("Midterm 2", "2026-12-20")}
        assert not suggested_matches(items[0], [items[1]])


def test_custom_merge_is_atomic_and_retains_sources_and_identity(tmp_path: Path) -> None:
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "UTC")
        store.add_course(course)
        old = add_manual(store, course, "Exam 1", "2026-12-15", kind="exam", tags=("keep",), reviewed=True)
        import_text(store, course, "Midterm 1 on December 20, 2026.")
        candidate = store.candidates(course.id)[0]
        changed = confirm(replace(old, day="2026-12-20"), course)
        # Another edit invalidates the preview. Neither evidence nor the proposal is consumed.
        store.save_item(confirm(old, course), old.revision)
        sources_before = store.db.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
        with pytest.raises(StaleState):
            accept_corrected_proposal(store, candidate, changed, old)
        assert store.candidates(course.id) == [candidate]
        assert store.db.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == sources_before
        current = store.item(old.id)
        result = accept_corrected_proposal(
            store, candidate, confirm(replace(current, day="2026-12-20"), course), current
        )
        assert result.id == old.id and result.tags == ("keep",) and result.day == "2026-12-20"
        assert result.review_status == "confirmed" and result.revision == current.revision + 1
        assert len(result.evidence) == 3 and not store.candidates(course.id)
        assert all(store.source(e.source_id) for e in result.evidence)
