"""Synced work that stops being eligible must not silently keep its Google event."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from syllabus_app.application import add_manual, merge_candidate, save_correction, weekly_view
from syllabus_app.domain import Course, Evidence, Source, WorkItem, confirm, new_id, revise
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.sync import execute, preview, select_target
from syllabus_app.terminal import Terminal


@pytest.fixture
def synced(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    provider = SimulatedProvider(tmp_path / "remote.sqlite3")
    target = select_target(store, provider, "primary")
    item = add_manual(store, course, "Exam A", "2026-12-15", "17:00", kind="exam", reviewed=True)
    assert [r.status for r in execute(store, provider, preview(store, provider))] == ["success"]
    yield store, provider, course, target, item
    provider.close()
    store.close()


def assert_warned(store, provider, item):
    plan = preview(store, provider)
    assert not plan.operations, "A warning is not a calendar write"
    assert len(plan.warnings) == 1
    assert "Exam A" in plan.warnings[0] and "on the calendar" in plan.warnings[0]
    assert "confirm" in plan.warnings[0] and "remove" in plan.warnings[0]
    view = weekly_view(store, datetime(2026, 12, 10, tzinfo=UTC), "UTC")
    assert [f.item.id for f in view.sync_failures] == [item.id]
    assert "on the calendar" in view.sync_failures[0].message


def test_clearing_the_date_of_a_synced_item_is_reported(synced):
    store, provider, course, target, item = synced
    save_correction(store, item, revise(item, day=None, start=None, end=None, all_day=True,
                                         date_status="needs_date"))
    assert_warned(store, provider, item)
    assert len(provider.app_events(target)) == 1


def test_a_suggested_merge_on_a_synced_item_is_reported(synced):
    store, provider, course, target, item = synced
    source = Source(new_id(), course.id, "a" * 64, "announcement.txt", 1, (False,))
    proposal = WorkItem(new_id(), course.id, "Exam A", kind="exam",
                        evidence=(Evidence(source.id, 1, "Exam A date will be announced later"),))
    store.import_candidates(source, (proposal,))
    merge_candidate(store, store.candidates(course.id)[0], item, False)
    assert_warned(store, provider, item)


def test_a_course_zone_edit_on_a_synced_item_is_reported(synced):
    store, provider, course, target, item = synced
    assert store.update_course(replace(course, timezone="America/Chicago"), course) == 1
    assert_warned(store, provider, item)


def test_confirming_again_clears_the_warning_and_sends_an_update(synced):
    store, provider, course, target, item = synced
    changed = replace(course, timezone="America/Chicago")
    store.update_course(changed, course)
    store.save_item(confirm(store.item(item.id), changed), store.item(item.id).revision)
    plan = preview(store, provider)
    assert not plan.warnings and [o.kind for o in plan.operations] == ["update"]


def test_removed_items_get_a_delete_not_a_warning(synced):
    store, provider, course, target, item = synced
    store.save_item(revise(item, review_status="removed"), item.revision)
    plan = preview(store, provider)
    assert not plan.warnings and [o.kind for o in plan.operations] == ["delete"]


def test_color_only_course_edit_keeps_work_confirmed_and_updates_the_event(synced):
    store, provider, course, target, item = synced
    color = "11" if course.color != "11" else "10"
    assert store.update_course(replace(course, color=color), course) == 0
    assert [o.kind for o in preview(store, provider).operations] == ["update"]


def test_plain_sync_prints_the_stale_event_warning(synced):
    store, provider, course, target, item = synced
    store.update_course(replace(course, timezone="America/Chicago"), course)
    output, answers = [], iter(["6", "8"])
    Terminal(store, provider, read=lambda prompt: (output.append(prompt), next(answers))[1], write=output.append).run()
    text = "\n".join(output)
    assert "Exam A is on the calendar" in text and "No approved changes" in text
