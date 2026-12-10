"""A mistaken import can be removed without erasing unrelated work or Sync state."""

from contextlib import closing
from dataclasses import replace
from datetime import date

import pytest

from plain import Pick, Script, run_plain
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
    drafts = expand_meetings(
        proposal, course, pattern.weekdays, pattern.start, pattern.end, date(2026, 9, 1), date(2026, 9, 3), set()
    )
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
            script = Script([Pick("version"), "2026-09-01", "2026-09-03", "-", "", "", "", "15", "yes"])
            review_meetings(Terminal(reopened, read=script.read, write=script.write))
            script.assert_consumed()
            assert any("previously reviewed; review again" in line for line in script.transcript)
            assert any("17:30" in line and "19:15" in line for line in script.transcript)
            live = [i for i in reopened.items(course.id) if i.kind == "meeting" and i.review_status != "removed"]
            assert [(i.day, i.start, i.end) for i in live] == [
                ("2026-09-01", "17:30", "19:15"),
                ("2026-09-03", "17:30", "19:15"),
            ]
            sync = preview(reopened, provider)
            assert sorted(op.kind for op in sync.operations) == ["create", "create", "delete", "delete"]
            assert all(r.status == "success" for r in execute(reopened, provider, sync))
            assert not preview(reopened, provider).operations
            assert len(provider.app_events(target)) == 3
            # A second review must retain existing dates instead of adding duplicates.
            script = Script([Pick("version"), "2026-09-01", "2026-09-03", "-", "", "", "", "15"])  # nothing new to save
            review_meetings(Terminal(reopened, read=script.read, write=script.write))
            script.assert_consumed()
            assert any("already" in line.lower() or "no new" in line.lower() for line in script.transcript), script.text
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
        assert reopened.db.execute("PRAGMA user_version").fetchone()[0] == 5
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


def test_restore_after_remove_brings_back_suggestions_work_and_schedule(workspace):
    store, course = workspace
    source = import_text(store, course, WRONG, "wrong-syllabus.txt")
    final, midterm = store.candidates(course.id)
    store.decide_candidate(midterm, None)  # The student discarded this proposal themselves.
    store.remove_source(store.preview_source_removal(source.id))
    assert not store.candidates(course.id) and not store.meeting_proposals(course.id)
    with pytest.raises(StaleState, match="removed from this course"):
        import_text(store, course, WRONG, "again.txt")  # Identical re-import stays suppressed.
    assert [s.id for s in store.removed_sources(course.id)] == [source.id]
    plan = store.preview_source_restore(source.id)
    assert [c.id for c in plan.candidates] == [final.id] and plan.reopen_schedule
    store.restore_source(plan)
    assert [c.id for c in store.candidates(course.id)] == [final.id], (
        "Only the suggestion dismissed by the removal returns"
    )
    assert store.meeting_proposals(course.id) and not store.removed_sources(course.id)
    assert import_text(store, course, WRONG, "again.txt").id == source.id  # No longer suppressed.


def test_restore_does_not_resurrect_work_removed_on_purpose(workspace):
    store, course = workspace
    source = import_text(store, course, WRONG, "wrong-syllabus.txt")
    final, midterm = store.candidates(course.id)
    store.decide_candidate(final, final)
    store.save_item(revise(final, review_status="removed"), final.revision)  # On purpose, before the syllabus removal.
    store.decide_candidate(midterm, midterm)
    store.remove_source(store.preview_source_removal(source.id))
    assert store.item(midterm.id).review_status == "removed"
    plan = store.preview_source_restore(source.id)
    assert [i.id for i in plan.items] == [midterm.id]
    store.restore_source(plan)
    assert store.item(midterm.id).review_status == "draft"
    assert store.item(final.id).review_status == "removed"


def test_restore_reopens_a_schedule_that_was_pending_and_stale_previews_fail(workspace):
    store, course = workspace
    source = import_text(store, course, WRONG, "wrong-syllabus.txt")
    store.remove_source(store.preview_source_removal(source.id))
    plan = store.preview_source_restore(source.id)
    assert plan.reopen_schedule
    store.restore_source(plan)
    assert len(store.meeting_proposals(course.id)) == 1
    with pytest.raises(ValueError, match="not removed"):
        store.preview_source_restore(source.id)
    with pytest.raises(StaleState):
        store.restore_source(plan)


def test_restore_of_a_removal_made_before_removals_were_recorded(workspace):
    store, course = workspace
    source = import_text(store, course, WRONG, "wrong-syllabus.txt")
    store.remove_source(store.preview_source_removal(source.id))
    with store.db:
        store.db.execute("UPDATE removed_sources SET record=NULL")
    plan = store.preview_source_restore(source.id)
    assert plan.legacy and len(plan.candidates) == 2 and not plan.items
    store.restore_source(plan)
    assert len(store.candidates(course.id)) == 2


def test_plain_restore_previews_and_no_keeps_it_removed_while_enter_restores(workspace):
    store, course = workspace
    source = import_text(store, course, WRONG, "wrong-syllabus.txt")
    store.remove_source(store.preview_source_removal(source.id))
    # Courses > More course actions > Restore a removed syllabus > choose the syllabus > answer the confirmation.
    transcript = run_plain(
        store,
        [Pick("Courses"), Pick("More course actions"), Pick("Restore a removed syllabus"), "1", "no", Pick("Quit")],
    )
    assert "wrong-syllabus.txt" in transcript and "Return 2 suggestions" in transcript
    assert "Syllabus left removed" in transcript and store.source_removed(source.id)
    transcript = run_plain(
        store, [Pick("Courses"), Pick("More course actions"), Pick("Restore a removed syllabus"), "1", "", Pick("Quit")]
    )  # Enter performs the chosen restore.
    assert "Syllabus wrong-syllabus.txt restored: 2 suggestions returned" in transcript and not store.source_removed(
        source.id
    )
    assert len(store.candidates(course.id)) == 2
