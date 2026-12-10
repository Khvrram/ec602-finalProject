"""A mistaken import can be removed without erasing unrelated work or Sync state."""

from contextlib import closing
from dataclasses import replace
from datetime import date

import pytest

from syllabus_app.application import add_manual, import_text, merge_candidate, save_correction
from syllabus_app.domain import Course, confirm, revise
from syllabus_app.meeting_review import review_meetings
from syllabus_app.meetings import expand_meetings
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import StaleState, Store
from syllabus_app.sync import execute, preview, select_target
from syllabus_app.terminal import Terminal


WRONG = "Lectures: Tue Thu 13:00-14:00\nFinal exam December 15, 2026\nMidterm exam October 20, 2026"
CORRECT = "Lectures: Tue + Thu, 5:30-7:15 pm (Room 201)\nInstructor’s oﬃce hours: Wed 4:30-5:30 pm"


@pytest.fixture
def workspace(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("TARGET", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        yield store, course


def save_classes(store, course, proposal, *, previously_reviewed=False):
    pattern = proposal.patterns[0]
    drafts = expand_meetings(proposal, course, pattern.weekdays, pattern.start, pattern.end,
                             date(2026, 9, 1), date(2026, 9, 3), set())
    items = tuple(replace(confirm(i, course), revision=1) for i in drafts)
    store.save_meetings(proposal, items, store.items(course.id), course, previously_reviewed=previously_reviewed)
    return items


def test_remove_wrong_import_then_recover_lectures_and_sync(workspace, tmp_path):
    store, course = workspace
    wrong = import_text(store, course, WRONG, "wrong-syllabus.txt")
    correct = import_text(store, course, CORRECT, "correct-syllabus.txt")
    wrong_schedule, correct_schedule = store.meeting_proposals(course.id)
    old_classes = save_classes(store, course, wrong_schedule)
    # Reproduce the user's hidden, already reviewed lecture proposal.
    store.save_meetings(correct_schedule, (), store.items(course.id), course)
    other_course = Course.create("OTHER", "Fall", 2026, "America/New_York")
    store.add_course(other_course)
    other_source = import_text(store, other_course, WRONG, "wrong-syllabus.txt")
    independent = add_manual(store, course, "Personal deadline", "2026-12-09", reviewed=True)
    with closing(SimulatedProvider(tmp_path / "calendar.sqlite3")) as provider:
        target = select_target(store, provider, "primary")
        assert all(r.status == "success" for r in execute(store, provider, preview(store, provider)))
        before = provider.app_events(target)
        plan = store.preview_source_removal(wrong.id)
        assert {i.title for i in plan.candidates} == {"Final exam", "Midterm exam"}
        assert plan.remove == old_classes and not plan.keep
        # A cancelled preview has no local or remote effects.
        assert store.meeting_proposals(course.id) == []
        assert all(store.item(i.id).review_status == "confirmed" for i in old_classes)
        assert provider.app_events(target) == before
        store.remove_source(plan)
        assert not store.candidates(course.id)
        assert store.item(independent.id) == independent
        assert store.imported_sources(course.id) == [correct]
        assert store.imported_sources(other_course.id) == [other_source]
        assert len(store.candidates(other_course.id)) == 2
        assert provider.app_events(target) == before  # Removal is local until approved Sync.
        assert all(store.source(e.source_id) for i in old_classes for e in i.evidence)
        with closing(Store(tmp_path / "work.sqlite3")) as reopened:
            assert reopened.source_removed(wrong.id) and not reopened.candidates(course.id)
            with pytest.raises(StaleState, match="removed from this course"):
                import_text(reopened, course, WRONG, "renamed-syllabus.txt")
            assert reopened.meeting_proposals(course.id, include_reviewed=True) == [correct_schedule]
            answers = iter(["1", "2026-09-01", "2026-09-03", "-", "15", "", "", "", "yes"])
            output = []
            review_meetings(Terminal(reopened, read=lambda _: next(answers), write=output.append))
            assert any("previously reviewed; review again" in line for line in output)
            assert any("17:30" in line and "19:15" in line for line in output)
            live = [i for i in reopened.items(course.id) if i.kind == "meeting" and i.review_status != "removed"]
            assert [(i.day, i.start, i.end) for i in live] == [
                ("2026-09-01", "17:30", "19:15"), ("2026-09-03", "17:30", "19:15")]
            sync = preview(reopened, provider)
            assert sorted(op.kind for op in sync.operations) == ["create", "create", "delete", "delete"]
            assert all(r.status == "success" for r in execute(reopened, provider, sync))
            assert not preview(reopened, provider).operations
            assert len(provider.app_events(target)) == 3
            # A second review must retain existing dates instead of adding duplicates.
            answers = iter(["1", "2026-09-01", "2026-09-03", "-", "15", "", "", "", "yes"])
            review_meetings(Terminal(reopened, read=lambda _: next(answers), write=output.append))
            assert not preview(reopened, provider).operations
            assert len(reopened.items(course.id)) == 5


def test_merged_work_is_retained_for_review_but_corrected_import_is_removed(workspace):
    store, course = workspace
    manual = add_manual(store, course, "Final exam", "2026-12-12", kind="exam", reviewed=True)
    source = import_text(store, course, WRONG)
    candidate, correction_candidate = store.candidates(course.id)
    merged = merge_candidate(store, candidate, manual, True)
    store.save_item(confirm(merged, course), merged.revision)
    store.decide_candidate(correction_candidate, correction_candidate)
    corrected = save_correction(store, correction_candidate, revise(correction_candidate, title="Renamed exam"))
    plan = store.preview_source_removal(source.id)
    assert [i.id for i in plan.keep] == [manual.id]
    assert [i.id for i in plan.remove] == [corrected.id]
    store.remove_source(plan)
    retained = store.item(manual.id)
    assert retained.review_status == "draft" and retained.day == candidate.day
    assert retained.evidence == plan.keep[0].evidence
    assert store.item(corrected.id).review_status == "removed"
    assert not store.meeting_proposals(course.id, include_reviewed=True)


@pytest.mark.parametrize("change", ["candidate", "item", "schedule"])
def test_stale_removal_preview_cannot_partially_remove_work(workspace, change):
    store, course = workspace
    source = import_text(store, course, WRONG)
    first, second = store.candidates(course.id)
    store.decide_candidate(first, first)
    plan = store.preview_source_removal(source.id)
    if change == "candidate":
        store.decide_candidate(second, None)
    elif change == "item":
        store.save_item(revise(first, title="Changed"), first.revision)
    else:
        store.save_meetings(store.meeting_proposals(course.id)[0], (), store.items(course.id), course)
    with pytest.raises(StaleState, match="preview removal again"):
        store.remove_source(plan)
    assert not store.source_removed(source.id)
    assert store.item(first.id).review_status != "removed"


def test_removal_failure_rolls_back_source_and_candidates(workspace, monkeypatch):
    store, course = workspace
    source = import_text(store, course, WRONG)
    first, second = store.candidates(course.id)
    store.decide_candidate(first, first)
    def fail(*_):
        raise RuntimeError("disk failure")
    monkeypatch.setattr(store, "_write_item", fail)
    with pytest.raises(RuntimeError, match="disk failure"):
        store.remove_source(store.preview_source_removal(source.id))
    assert store.item(first.id) == first
    assert store.candidates(course.id) == [second]
    assert store.meeting_proposals(course.id) and not store.source_removed(source.id)


def test_schema_two_migration_preserves_saved_imports(workspace, tmp_path):
    store, course = workspace
    source = import_text(store, course, WRONG)
    store.db.execute("DROP TABLE removed_sources")
    store.db.execute("PRAGMA user_version=2")
    store.db.commit()
    with closing(Store(tmp_path / "work.sqlite3")) as reopened:
        assert reopened.db.execute("PRAGMA user_version").fetchone()[0] == 3
        assert reopened.imported_sources(course.id) == [source]
        assert len(reopened.candidates(course.id)) == 2
        reopened.remove_source(reopened.preview_source_removal(source.id))
        assert not reopened.candidates(course.id)


def test_stale_meeting_review_and_candidate_cannot_restore_removed_source(workspace):
    store, course = workspace
    source = import_text(store, course, WRONG)
    candidate = store.candidates(course.id)[0]
    schedule = store.meeting_proposals(course.id)[0]
    store.remove_source(store.preview_source_removal(source.id))
    with pytest.raises(StaleState):
        store.decide_candidate(candidate, candidate)
    with pytest.raises(StaleState):
        save_classes(store, course, schedule)
    with pytest.raises(StaleState):
        save_classes(store, course, schedule, previously_reviewed=True)
    assert not store.items()
