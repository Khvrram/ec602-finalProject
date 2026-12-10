"""Public local actions: no-syllabus work, provenance, atomicity and review gates."""

from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
import json
import sqlite3

import pytest

from syllabus_app.application import (
    add_manual,
    correct_proposal,
    import_file,
    import_text,
    merge_candidate,
    save_correction,
    suggested_matches,
    weekly_view,
)
from syllabus_app.domain import Course, confirm, eligible, event_payload, local_instant, revise
from syllabus_app.store import StaleState, Store


def test_older_records_keep_colors_sources_and_sync_mappings(tmp_path: Path) -> None:
    path = tmp_path / "work.sqlite3"
    store = Store(path)
    course = replace(Course.create("LEGACY", "Fall", 2026, "UTC"), color="11")
    store.add_course(course)
    item = add_manual(store, course, "Saved report", "2026-12-10")
    source = store.source(item.evidence[0].source_id)
    mapping = {"event_id": "existing-event", "version": "existing-version"}
    store.save_mapping(item.id, "original-target", mapping, None)
    # Records written before cleanup included these otherwise unused fields.
    with store.db:
        for table, identity, field, value in [
            ("courses", course.id, "color_override", True),
            ("sources", source.id, "result", "readable"),
        ]:
            data = json.loads(store.db.execute(f"SELECT data FROM {table} WHERE id=?", (identity,)).fetchone()[0])
            data[field] = value
            store.db.execute(f"UPDATE {table} SET data=? WHERE id=?", (json.dumps(data), identity))
    store.close()
    reopened = Store(path)
    try:
        assert reopened.courses() == [course] and reopened.course(course.id) == course
        assert reopened.source(source.id) == source and reopened.item(item.id) == item
        updated = replace(course, name="Renamed")
        reopened.update_course(updated, course)
        assert reopened.course(course.id) == updated
        assert reopened.item(item.id).id == item.id
        assert reopened.mapping(item.id, "original-target") == mapping
        with pytest.raises(StaleState, match="Course changed"):
            reopened.update_course(replace(course, color="2"), course)
        assert reopened.course(course.id) == updated
    finally:
        reopened.close()


@pytest.fixture
def local(tmp_path: Path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO 102", "Fall", 2026, "America/New_York")
    store.add_course(course)
    yield store, course
    store.close()


def test_no_syllabus_later_date_preserves_identity_and_organization(local, tmp_path: Path) -> None:
    store, course = local
    original = add_manual(store, course, "Project outline")
    organized = revise(original, tags=("team",), important=True, done=True, reminder_minutes=60)
    store.save_item(organized, original.revision)
    reopened = Store(tmp_path / "work.sqlite3")
    try:
        assert reopened.item(original.id) == organized
        import_text(reopened, course, "Update: Project outline is due November 24, 2026 at 18:00.")
        candidate = reopened.candidates(course.id)[0]
        assert suggested_matches(candidate, reopened.items(course.id)) == [organized]
        merged = merge_candidate(reopened, candidate, organized, True)
        assert merged.id == original.id and len(merged.evidence) == 2
        assert merged.tags == ("team",) and merged.important and merged.done and merged.reminder_minutes == 60
        assert not eligible(merged)
        approved = confirm(merged, course)
        reopened.save_item(approved, merged.revision)
        payload = event_payload(approved, course)
        assert payload["start"]["dateTime"] == "2026-11-24T18:00:00-05:00"
        assert "[Done]" in payload["summary"] and "[Important]" in payload["summary"]
        assert payload["reminders"]["overrides"] == []
        assert "attendees" not in payload and "status" not in payload
    finally:
        reopened.close()


def test_reimport_rename_and_changed_source_never_overwrite(local) -> None:
    store, course = local
    source = import_text(store, course, "Assignment Alpha due November 19, 2026.", "first.txt")
    candidate = store.candidates(course.id)[0]
    store.decide_candidate(candidate, candidate)
    edited = revise(candidate, title="My corrected title", day="2026-11-23", important=True)
    store.save_item(edited, candidate.revision)
    same = import_text(store, course, "Assignment Alpha due November 19, 2026.", "renamed.txt")
    assert source == same and store.candidates(course.id) == []
    newer = import_text(store, course, "Correction: Assignment Alpha is now due November 20, 2026.")
    assert newer.version == 2
    assert store.item(edited.id) == edited
    proposal = store.candidates(course.id)[0]
    merged = merge_candidate(store, proposal, edited, False)
    assert merged.title == "My corrected title" and merged.day == "2026-11-23" and merged.important
    assert len(merged.evidence) == 2 and len(store.items()) == 1
    import_text(store, course, "No exact work in this snapshot.")
    assert store.item(edited.id).review_status != "removed"


def test_discard_and_two_source_conflicts_remain_deliberate(local) -> None:
    store, course = local
    old = add_manual(store, course, "Project report", "2026-11-19")
    import_text(store, course, "Project report due November 20, 2026.")
    import_text(store, course, "Project report due November 21, 2026.")
    first, second = store.candidates(course.id)
    assert store.item(old.id).day == "2026-11-19"
    store.decide_candidate(first, None)
    merged = merge_candidate(store, second, old, True)
    assert merged.day == "2026-11-21" and merged.review_status == "draft"
    assert len(store.items()) == 1 and not store.candidates(course.id)
    with pytest.raises(StaleState):
        store.decide_candidate(second, second)


def test_color_override_does_not_follow_import_or_importance(local) -> None:
    store, course = local
    item = add_manual(store, course, "Report", "2026-11-19")
    approved = confirm(item, course)
    store.save_item(approved, item.revision)
    custom = replace(course, color="11")
    store.update_course(custom, course)
    changed = store.item(item.id)
    assert changed.review_status == "confirmed"  # A color change needs a Sync update, not re-approval.
    marked = revise(changed, important=True)
    store.save_item(marked, changed.revision)
    import_text(store, custom, "Project details date TBA.")
    assert store.course(course.id).color == "11"
    assert event_payload(confirm(marked, custom), custom)["colorId"] == "11"


def test_unknown_dates_and_edits_need_new_confirmation(local) -> None:
    store, course = local
    unknown = add_manual(store, course, "Project")
    with pytest.raises(ValueError, match="Supply a date"):
        confirm(unknown, course)
    approved = confirm(revise(unknown, day="2026-11-19", date_status="needs_review"), course)
    assert eligible(approved)
    assert not eligible(revise(approved, title="New title"))
    assert not eligible(revise(approved, day=None, date_status="needs_date"))
    with pytest.raises(ValueError, match="confirmed"):
        replace(unknown, review_status="confirmed")


@pytest.mark.parametrize(
    "day,clock,reason",
    [
        ("2026-03-08", "02:30", "does not exist"),
        ("2026-11-01", "01:30", "ambiguous"),
    ],
)
def test_dst_gaps_and_folds_are_rejected(day: str, clock: str, reason: str, local) -> None:
    store, course = local
    item = add_manual(store, course, "Exam", day, clock)
    with pytest.raises(ValueError, match=reason):
        confirm(item, course)


def test_all_day_end_point_duration_and_reminders(local) -> None:
    store, course = local
    all_day = confirm(add_manual(store, course, "Report", "2026-12-31"), course)
    payload = event_payload(all_day, course)
    assert payload["end"] == {"date": "2027-01-01"}
    assert payload["reminders"]["overrides"] == [{"method": "popup", "minutes": 900}]
    timed = confirm(add_manual(store, course, "Quiz", "2026-12-08", "23:55"), course)
    payload = event_payload(timed, course)
    assert payload["end"]["dateTime"] == "2026-12-09T00:00:00-05:00"  # 15 minutes would cross midnight
    assert payload["reminders"]["overrides"][0]["minutes"] == 1440
    assert "Point deadline" in payload["description"]
    assert local_instant("2026-12-08", "18:00", course.timezone).utcoffset() == timedelta(hours=-5)


def test_week_boundaries_overdue_and_undated(local) -> None:
    store, course = local
    previous = add_manual(store, course, "Sunday", "2026-12-06")
    store.save_item(confirm(previous, course), previous.revision)
    monday = add_manual(store, course, "Monday", "2026-12-07")
    store.save_item(confirm(monday, course), monday.revision)
    next_week = add_manual(store, course, "Next Monday", "2026-12-14")
    unknown = add_manual(store, course, "Unknown")
    view = weekly_view(store, datetime.fromisoformat("2026-12-08T12:00:00-05:00"), course.timezone)
    assert [i.id for i in view.week] == [monday.id]
    assert {i.id for i in view.overdue} == {previous.id, monday.id}
    assert [i.id for i in view.needs_dates] == [unknown.id]
    assert next_week.id not in {i.id for i in view.week}


def test_stale_save_and_failed_merge_are_atomic(local) -> None:
    store, course = local
    item = add_manual(store, course, "Report")
    changed = revise(item, important=True)
    store.save_item(changed, item.revision)
    with pytest.raises(StaleState):
        store.save_item(revise(item, title="stale"), item.revision)
    import_text(store, course, "Report due November 24, 2026.")
    candidate = store.candidates(course.id)[0]
    with pytest.raises(StaleState):
        merge_candidate(store, candidate, item, True)
    assert store.candidates(course.id) == [candidate]
    assert store.item(item.id) == changed


def test_removed_work_cannot_be_resurrected_by_import(local) -> None:
    store, course = local
    item = add_manual(store, course, "Report")
    removed = revise(item, review_status="removed")
    store.save_item(removed, item.revision)
    import_text(store, course, "Report due November 24, 2026.")
    with pytest.raises(ValueError, match="Removed"):
        merge_candidate(store, store.candidates(course.id)[0], removed, True)
    assert store.item(item.id).review_status == "removed"


def test_source_scope_and_bad_file_do_not_change_saved_state(local, tmp_path: Path) -> None:
    store, course = local
    other = Course.create("OTHER", "Fall", 2026, "America/New_York")
    store.add_course(other)
    item = add_manual(store, other, "Other work")
    import_text(store, course, "Report due November 24, 2026.")
    with pytest.raises(ValueError, match="selected course"):
        merge_candidate(store, store.candidates(course.id)[0], item, True)
    invalid = tmp_path / "bad.pdf"
    invalid.write_bytes(b"%PDF-1.7\nnot a valid PDF body\n")
    with pytest.raises(ValueError, match="damaged or truncated"):
        import_file(store, course, invalid)
    empty = tmp_path / "empty.txt"
    empty.write_text("")
    with pytest.raises(ValueError, match="No readable"):
        import_file(store, course, empty)
    assert len(store.items()) == 1 and len(store.candidates(course.id)) == 1


def test_newer_database_schema_is_not_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "newer.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:  # a bare `with` commits but never closes
        db.execute("PRAGMA user_version = 99")
    with pytest.raises(ValueError, match="newer"):
        Store(path)


def test_ocr_failure_is_recoverable_and_never_an_empty_success(local, tmp_path: Path, monkeypatch) -> None:
    from rapidocr.inference_engine.onnxruntime.main import ONNXRuntimeError

    store, course = local
    source = tmp_path / "scan.pdf"
    source.write_bytes(b"synthetic input replaced at the reader boundary")

    def failed_reader(path, progress=None):
        raise ONNXRuntimeError("Simulated inference failure")

    monkeypatch.setattr("syllabus_app.application.read_file", failed_reader)
    with pytest.raises(ValueError, match="run OCR"):
        import_file(store, course, source)
    assert not store.items() and not store.candidates(course.id)
    assert store.db.execute("SELECT count(*) FROM sources").fetchone()[0] == 0


def test_correction_before_merge_and_atomic_stale_correction(local) -> None:
    store, course = local
    old = add_manual(store, course, "Project outline")
    import_text(store, course, "Project outline due 03/04/2026")
    proposal = store.candidates(course.id)[0]
    corrected = correct_proposal(store, proposal, replace(proposal, day="2026-03-04", date_status="needs_review"))
    assert store.item(old.id).day is None
    assert store.candidates(course.id) == [corrected] and len(corrected.evidence) == 2
    count = store.db.execute("SELECT count(*) FROM sources").fetchone()[0]
    with pytest.raises(StaleState):
        correct_proposal(store, proposal, replace(proposal, day="2026-04-03", date_status="needs_review"))
    assert store.db.execute("SELECT count(*) FROM sources").fetchone()[0] == count
    merged = merge_candidate(store, corrected, old, True)
    assert merged.day == "2026-03-04" and merged.id == old.id
    assert len(merged.evidence) == 3 and not store.candidates(course.id)


def test_manual_correction_failure_rolls_back_its_new_source(local) -> None:
    store, course = local
    old = add_manual(store, course, "Report", "2026-12-09")
    store.save_item(revise(old, important=True), old.revision)
    count = store.db.execute("SELECT count(*) FROM sources").fetchone()[0]
    with pytest.raises(StaleState):
        save_correction(store, old, revise(old, day="2026-12-10"))
    assert store.db.execute("SELECT count(*) FROM sources").fetchone()[0] == count
    assert store.item(old.id).day == "2026-12-09"


def test_previous_day_overflow_cannot_be_confirmed(local) -> None:
    store, course = local
    item = add_manual(store, course, "Ancient date", "0001-01-01")
    with pytest.raises(ValueError, match="previous-day reminder"):
        confirm(item, course)
    assert not eligible(store.item(item.id))
