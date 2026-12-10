"""Calendar cleanup scope, confirmation, recovery and ordinary Sync behavior."""

from copy import deepcopy
from dataclasses import replace
from datetime import date
from pathlib import Path
import sqlite3

import pytest

from syllabus_app.application import add_manual
from syllabus_app.calendar_clear import execute_clear, preview_clear
from syllabus_app.domain import Course, confirm, event_payload, new_id, revise
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import StaleState, Store
from syllabus_app.sync import execute, preview, select_target
from syllabus_app.terminal import Back, Terminal


class Calendar(SimulatedProvider):
    def __init__(self, path: Path) -> None:
        super().__init__(path)
        self.deletes = 0
        self.failure = ""

    def calendars(self):
        return [replace(t, timezone="America/New_York") for t in super().calendars()]

    def delete(self, target, event_id, version) -> None:
        self.deletes += 1
        failure, self.failure = self.failure, ""
        if failure == "before":
            raise TimeoutError("No response before delete")
        super().delete(target, event_id, version)
        if failure == "after":
            raise TimeoutError("Lost delete response")
        if failure == "interrupt":
            raise KeyboardInterrupt


@pytest.fixture
def workspace(tmp_path: Path):
    store = Store(tmp_path / "work.sqlite3")
    provider = Calendar(tmp_path / "calendar.sqlite3")
    course = Course.create("CLEAR TEST", "Fall", 2026, "America/New_York")
    store.add_course(course)
    target = select_target(store, provider, "primary")
    yield store, provider, course, target
    provider.close()
    store.close()


def add_sent(store, provider, course, title="Report", day="2026-12-09", start=None):
    draft = add_manual(store, course, title, day, start)
    item = confirm(draft, course)
    store.save_item(item, draft.revision)
    assert all(r.status == "success" for r in execute(store, provider, preview(store, provider)))
    return item


def test_inclusive_cutoff_uses_calendar_zone_and_preserves_other_events(workspace):
    store, provider, course, target = workspace
    all_day = add_sent(store, provider, course)
    late = add_sent(store, provider, course, "Late", start="23:59")
    future = add_sent(store, provider, course, "Future", "2026-12-10")
    tokyo = Course.create("TOKYO", "Fall", 2026, "Asia/Tokyo")
    store.add_course(tokyo)
    previous_day = add_sent(store, provider, tokyo, "Previous NY day", "2026-12-10", "09:00")
    orphan = event_payload(all_day, course)
    orphan["extendedProperties"]["private"]["item"] = new_id()
    provider.create(target, "orphaned-workspace-event", orphan)
    unrelated = deepcopy(orphan)
    unrelated.pop("extendedProperties")
    provider.create(target, "unrelated", unrelated)
    other = select_target(store, provider, provider.calendars()[1].calendar_id)
    execute(store, provider, preview(store, provider))
    other_events = deepcopy(provider.app_events(other))
    select_target(store, provider, "primary")
    plan = preview_clear(store, provider, date(2026, 12, 9))
    assert len(plan.job["events"]) == 4 and provider.deletes == 0
    output = []
    ui = Terminal(store, provider, read=lambda _: "", write=output.append)
    assert ui.clear_calendar(date(2026, 12, 9)) == 2
    assert "2026-12-09T19:00-05:00" in "\n".join(output)
    assert all(r.status == "deleted" for r in execute_clear(store, provider, plan))
    assert {e.id for e in provider.app_events(target)} == {"unrelated", store.mapping(future.id, target.key)["remote_id"]}
    assert provider.app_events(other) == other_events
    assert len(store.items()) == 4 and store.item(all_day.id) == all_day
    assert not preview(store, provider).operations
    assert not preview_clear(store, provider, date(2026, 12, 9)).job["events"]
    for item in (all_day, late, previous_day):
        assert store.mapping(item.id, target.key)["cleared_revision"] == item.revision


@pytest.mark.parametrize("answer", ["", "yes", "DELETE wrong THROUGH 2026-12-09", "/back"])
def test_no_clear_without_the_exact_confirmation(workspace, answer):
    store, provider, course, target = workspace
    item = add_sent(store, provider, course)
    mapping = store.mapping(item.id, target.key)
    output = []
    ui = Terminal(store, provider, read=lambda _: answer, write=output.append)
    if answer == "/back":
        with pytest.raises(Back):
            ui.clear_calendar(date(2026, 12, 9))
    else:
        assert ui.clear_calendar(date(2026, 12, 9)) == 2
    assert provider.deletes == 0 and store.clear_job(target.key) is None
    assert store.mapping(item.id, target.key) == mapping
    assert target.calendar_id in "\n".join(output) and "America/New_York" in "\n".join(output)


def test_confirmation_deletes_and_an_explicit_edit_can_restore(workspace):
    store, provider, course, target = workspace
    item = add_sent(store, provider, course)
    old_id = store.mapping(item.id, target.key)["remote_id"]
    ui = Terminal(store, provider, read=lambda _: f"DELETE {target.calendar_id} THROUGH 2026-12-09", write=lambda _: None)
    assert ui.clear_calendar(date(2026, 12, 9)) == 0
    assert not preview(store, provider).operations
    draft = revise(item, day="2026-12-20")
    store.save_item(draft, item.revision)
    approved = confirm(draft, course)
    store.save_item(approved, draft.revision)
    assert [op.kind for op in preview(store, provider).operations] == ["create"]
    execute(store, provider, preview(store, provider))
    assert store.mapping(item.id, target.key)["remote_id"] != old_id


@pytest.mark.parametrize("failure", ["after", "interrupt"])
def test_lost_delete_or_process_exit_resumes_without_second_write(workspace, tmp_path, failure):
    store, provider, course, target = workspace
    item = add_sent(store, provider, course)
    plan = preview_clear(store, provider, date(2026, 12, 9))
    provider.failure = failure
    if failure == "interrupt":
        with pytest.raises(KeyboardInterrupt):
            execute_clear(store, provider, plan)
    else:
        assert execute_clear(store, provider, plan)[0].status == "retry"
    with pytest.raises(StaleState, match="pending calendar clear"):
        preview(store, provider)
    reopened = Store(tmp_path / "work.sqlite3")
    try:
        resume = preview_clear(reopened, provider, date(2026, 1, 1))
        assert resume.previous and resume.job["cutoff"] == "2026-12-09"
        assert execute_clear(reopened, provider, resume)[0].status == "deleted"
        assert provider.deletes == 1 and reopened.clear_job(target.key) is None
        mapping = reopened.mapping(item.id, target.key)
        assert mapping and mapping["deleted"]
        assert not preview(reopened, provider).operations
    finally:
        reopened.close()


@pytest.mark.parametrize("failure,expected", [("before", "cancelled"), ("after", "deleted")])
def test_cancel_pending_clear_verifies_previous_effects_without_deleting(workspace, failure, expected):
    store, provider, course, target = workspace
    item = add_sent(store, provider, course)
    provider.failure = failure
    execute_clear(store, provider, preview_clear(store, provider, date(2026, 12, 9)))
    result = execute_clear(store, provider, preview_clear(store, provider, date(2026, 12, 9)), cancel=True)
    assert [r.status for r in result] == [expected] and provider.deletes == 1
    assert store.clear_job(target.key) is None
    assert store.mapping(item.id, target.key)["deleted"] == (expected == "deleted")
    assert not preview(store, provider).operations


def test_remote_change_skips_deletion_and_requires_a_fresh_preview(workspace):
    store, provider, course, target = workspace
    item = add_sent(store, provider, course)
    plan = preview_clear(store, provider, date(2026, 12, 9))
    remote = provider.app_events(target)[0]
    provider.update(target, remote.id, {**remote.payload, "summary": "Changed elsewhere"}, remote.version)
    assert execute_clear(store, provider, plan)[0].status == "skipped"
    assert provider.deletes == 0 and not store.mapping(item.id, target.key)["deleted"]
    fresh = preview_clear(store, provider, date(2026, 12, 9))
    assert fresh.job["events"][0]["remote"]["payload"]["summary"] == "Changed elsewhere"
    assert execute_clear(store, provider, fresh)[0].status == "deleted"


def test_partial_batch_retains_progress_and_retries_only_uncertain_deletion(workspace):
    store, provider, course, target = workspace
    add_sent(store, provider, course, "First", "2026-12-08")
    add_sent(store, provider, course, "Second", "2026-12-09")
    provider.failure = "after"
    results = execute_clear(store, provider, preview_clear(store, provider, date(2026, 12, 9)))
    assert [r.status for r in results] == ["retry", "deleted"]
    assert provider.deletes == 2
    resumed = execute_clear(store, provider, preview_clear(store, provider, date(2026, 12, 9)))
    assert [r.title for r in resumed] == ["[CLEAR TEST] First"]
    assert resumed[0].status == "deleted" and provider.deletes == 2
    assert not preview(store, provider).operations


def test_pending_sync_stale_work_and_target_switch_block_clear(workspace):
    store, provider, course, target = workspace
    item = add_sent(store, provider, course)
    plan = preview_clear(store, provider, date(2026, 12, 9))
    mapping = store.mapping(item.id, target.key)
    pending = {**mapping, "pending": {"kind": "update"}}
    store.save_mapping(item.id, target.key, pending, mapping)
    with pytest.raises(StaleState, match="pending Sync"):
        execute_clear(store, provider, plan)
    store.save_mapping(item.id, target.key, mapping, pending)
    store.save_item(revise(item, important=True), item.revision)
    with pytest.raises(StaleState, match="mapping changed"):
        execute_clear(store, provider, plan)
    select_target(store, provider, provider.calendars()[1].calendar_id)
    with pytest.raises(StaleState, match="selection"):
        execute_clear(store, provider, plan)
    assert provider.deletes == 0


def test_an_earlier_sync_preview_cannot_write_during_clear(workspace):
    store, provider, course, target = workspace
    item = add_sent(store, provider, course)
    changed = confirm(revise(item, important=True), course)
    # Store requires one revision per save; retain a real draft transition.
    draft = revise(item, important=True)
    store.save_item(draft, item.revision)
    store.save_item(changed, draft.revision)
    sync_plan = preview(store, provider)
    provider.failure = "before"
    execute_clear(store, provider, preview_clear(store, provider, date(2026, 12, 9)))
    assert execute(store, provider, sync_plan)[0].status == "retry"
    remote = provider.app_events(target)[0]
    assert "[Important]" not in remote.payload["summary"]


def test_second_process_cannot_cancel_a_delete_in_flight(workspace, tmp_path, monkeypatch):
    store, provider, course, target = workspace
    add_sent(store, provider, course)
    other = Store(tmp_path / "work.sqlite3")
    other.db.execute("PRAGMA busy_timeout=0")
    original = provider.delete
    def concurrent_cancel(target, event_id, version):
        plan = preview_clear(other, provider, date(2026, 12, 9))
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            execute_clear(other, provider, plan, cancel=True)
        original(target, event_id, version)
    monkeypatch.setattr(provider, "delete", concurrent_cancel)
    try:
        assert execute_clear(store, provider, preview_clear(store, provider, date(2026, 12, 9)))[0].status == "deleted"
        assert not preview(other, provider).operations and provider.deletes == 1
    finally:
        other.close()
