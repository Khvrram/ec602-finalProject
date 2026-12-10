"""Failure-oriented tests at the store/provider boundary, with no live account."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from syllabus_app.application import add_manual, import_text
from syllabus_app.domain import Course, confirm, revise
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import StaleState, Store
from syllabus_app.sync import Conflict, ProviderError, Target, accept_remote_version, execute, inspect_conflict, preview, select_target


class FaultProvider(SimulatedProvider):
    """Fail a selected write either before or after it reaches the remote store."""
    def __init__(self, path: Path) -> None:
        super().__init__(path)
        self.calls = {"create": 0, "update": 0, "delete": 0}
        self.fail: tuple[str, int, str] | None = None

    def boundary(self, kind: str, stage: str) -> None:
        if stage == "before":
            self.calls[kind] += 1
        if self.fail == (kind, self.calls[kind], stage):
            self.fail = None
            raise TimeoutError("Simulated lost response")

    def create(self, target: Target, event_id: str, payload: dict[str, Any]):
        self.boundary("create", "before")
        result = super().create(target, event_id, payload)
        self.boundary("create", "after")
        return result

    def update(self, target: Target, event_id: str, payload: dict[str, Any], version: str):
        self.boundary("update", "before")
        result = super().update(target, event_id, payload, version)
        self.boundary("update", "after")
        return result

    def delete(self, target: Target, event_id: str, version: str) -> None:
        self.boundary("delete", "before")
        super().delete(target, event_id, version)
        self.boundary("delete", "after")


@pytest.fixture
def sync_state(tmp_path: Path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    provider = FaultProvider(tmp_path / "remote.sqlite3")
    target = select_target(store, provider, "primary")
    yield store, provider, course, target
    provider.close()
    store.close()


def approved(store, course, title="Report"):
    draft = add_manual(store, course, title, "2026-12-09", "18:00")
    item = confirm(draft, course)
    store.save_item(item, draft.revision)
    return item


def send(store, provider):
    return execute(store, provider, preview(store, provider))


def test_repeat_sync_and_pending_create_after_timeout_survive_restart(sync_state, tmp_path: Path) -> None:
    store, provider, course, target = sync_state
    item = approved(store, course)
    provider.fail = ("create", 1, "after")
    assert send(store, provider)[0].status == "retry"
    mapping = store.mapping(item.id, target.key)
    assert mapping and mapping["pending"] and provider.get(target, mapping["remote_id"])
    reopened = Store(tmp_path / "work.sqlite3")
    remote = SimulatedProvider(tmp_path / "remote.sqlite3")
    try:
        assert send(reopened, remote)[0].status == "success"
        assert not preview(reopened, remote).operations
        after = reopened.mapping(item.id, target.key)
        assert after and after["remote_id"] == mapping["remote_id"] and not after["pending"]
        assert remote.db.execute("SELECT count(*) FROM events").fetchone()[0] == 1
    finally:
        remote.close()
        reopened.close()


def test_partial_batch_retries_only_uncertain_operation(sync_state) -> None:
    store, provider, course, target = sync_state
    first, second = approved(store, course, "First"), approved(store, course, "Second")
    provider.fail = ("create", 2, "after")
    assert [o.status for o in send(store, provider)] == ["success", "retry"]
    again = preview(store, provider)
    assert [op.item_id for op in again.operations] == [second.id]
    assert execute(store, provider, again)[0].status == "success"
    assert provider.calls["create"] == 2
    assert store.mapping(first.id, target.key)["last_revision"] == first.revision


@pytest.mark.parametrize("kind", ["update", "delete"])
def test_uncertain_update_and_delete_are_reconciled_without_second_write(sync_state, kind: str) -> None:
    store, provider, course, target = sync_state
    item = approved(store, course)
    send(store, provider)
    mapping = store.mapping(item.id, target.key)
    changed = revise(item, review_status="removed") if kind == "delete" else revise(item, tags=("urgent",), done=True)
    store.save_item(changed, item.revision)
    if kind == "update":
        confirmed = confirm(changed, course)
        store.save_item(confirmed, changed.revision)
    provider.fail = (kind, 1, "after")
    assert send(store, provider)[0].status == "retry"
    assert send(store, provider)[0].status == "success"
    assert provider.calls[kind] == 1 and not preview(store, provider).operations
    remote = provider.get(target, mapping["remote_id"])
    if kind == "delete":
        assert remote is None
    else:
        assert remote and "Tags: urgent" in remote.payload["description"]
        assert remote.payload["reminders"]["overrides"] == []


def test_pending_unperformed_write_cannot_send_a_stale_confirmation(sync_state) -> None:
    store, provider, course, target = sync_state
    item = approved(store, course)
    provider.fail = ("create", 1, "before")
    send(store, provider)
    old_id = store.mapping(item.id, target.key)["remote_id"]
    draft = revise(item, day=None, date_status="needs_date")
    store.save_item(draft, item.revision)
    result = send(store, provider)[0]
    assert "cancelled stale" in result.message and not preview(store, provider).operations
    assert provider.get(target, old_id) is None
    dated = revise(draft, day="2026-12-11", date_status="needs_review")
    store.save_item(dated, draft.revision)
    final = confirm(dated, course)
    store.save_item(final, dated.revision)
    assert send(store, provider)[0].status == "success"
    assert store.mapping(item.id, target.key)["remote_id"] == old_id


@pytest.mark.parametrize("stage", ["before", "after"])
def test_remove_import_with_uncertain_create_never_recreates_it(sync_state, stage):
    store, provider, course, target = sync_state
    source = import_text(store, course, "Final exam December 15, 2026")
    candidate = store.candidates(course.id)[0]
    item = replace(confirm(candidate, course), revision=1)
    store.decide_candidate(candidate, item)
    provider.fail = ("create", 1, stage)
    assert send(store, provider)[0].status == "retry"
    mapping = store.mapping(item.id, target.key)
    assert mapping["pending"]
    store.remove_source(store.preview_source_removal(source.id))
    assert store.mapping(item.id, target.key) == mapping
    # First reconcile the interrupted write; only a new preview authorizes deletion.
    assert preview(store, provider).operations[0].kind == "reconcile"
    assert send(store, provider)[0].status == "success"
    next_plan = preview(store, provider)
    assert [op.kind for op in next_plan.operations] == (["delete"] if stage == "after" else [])
    assert all(result.status == "success" for result in execute(store, provider, next_plan))
    assert not provider.app_events(target) and not preview(store, provider).operations
    assert provider.calls["create"] == 1


def test_applied_uncertain_write_is_reconciled_but_new_draft_is_not_sent(sync_state) -> None:
    store, provider, course, target = sync_state
    item = approved(store, course)
    provider.fail = ("create", 1, "after")
    send(store, provider)
    changed = revise(item, title="Unconfirmed change")
    store.save_item(changed, item.revision)
    assert send(store, provider)[0].status == "success"
    mapping = store.mapping(item.id, target.key)
    assert mapping["last_revision"] == item.revision and not preview(store, provider).operations
    assert "Unconfirmed" not in provider.get(target, mapping["remote_id"]).payload["summary"]


def test_only_confirmed_resolved_work_creates_or_updates(sync_state) -> None:
    store, provider, course, target = sync_state
    add_manual(store, course, "Undated")
    add_manual(store, course, "Draft", "2026-12-09")
    removed = add_manual(store, course, "Removed", "2026-12-09")
    store.save_item(revise(removed, review_status="removed"), removed.revision)
    assert not preview(store, provider).operations
    assert provider.calls == {"create": 0, "update": 0, "delete": 0}


def test_target_switch_and_reconnect_keep_each_mapping(sync_state) -> None:
    store, provider, course, primary = sync_state
    item = approved(store, course)
    send(store, provider)
    primary_id = store.mapping(item.id, primary.key)["remote_id"]
    study = select_target(store, provider, provider.calendars()[1].calendar_id)
    assert preview(store, provider).operations[0].kind == "create"
    send(store, provider)
    assert store.mapping(item.id, study.key)["remote_id"] != primary_id
    store.set_setting("target", None)
    with pytest.raises(ProviderError, match="Connect"):
        preview(store, provider)
    reconnected = select_target(store, provider, "primary")
    assert reconnected.calendar_id != "primary" and reconnected == primary
    assert not preview(store, provider).operations
    assert provider.get(primary, primary_id)


def test_account_change_requires_explicit_selection(sync_state, tmp_path: Path) -> None:
    store, provider, course, primary = sync_state
    item = approved(store, course)
    send(store, provider)
    other = SimulatedProvider(tmp_path / "remote.sqlite3", "another-student")
    try:
        with pytest.raises(ProviderError):
            preview(store, other)
        second = select_target(store, other, "primary")
        assert second.key != primary.key
        assert preview(store, other).operations[0].kind == "create"
        send(store, other)
        assert store.mapping(item.id, primary.key) and store.mapping(item.id, second.key)
    finally:
        other.close()


def test_readonly_target_does_not_replace_selection(sync_state) -> None:
    store, provider, course, target = sync_state
    with pytest.raises(ProviderError, match="writable"):
        select_target(store, provider, provider.calendars()[2].calendar_id)
    assert preview(store, provider).target == target


def test_stale_item_preview_and_target_preview_cannot_write(sync_state) -> None:
    store, provider, course, target = sync_state
    item = approved(store, course)
    plan = preview(store, provider)
    store.save_item(revise(item, title="Changed"), item.revision)
    assert execute(store, provider, plan)[0].status == "retry"
    assert provider.calls["create"] == 0
    select_target(store, provider, provider.calendars()[1].calendar_id)
    with pytest.raises(StaleState, match="selection changed"):
        execute(store, provider, plan)


def test_two_executors_cannot_replay_a_preview(sync_state) -> None:
    store, provider, course, target = sync_state
    approved(store, course)
    plan = preview(store, provider)
    assert execute(store, provider, plan)[0].status == "success"
    assert execute(store, provider, plan)[0].status == "retry"
    assert provider.calls["create"] == 1


def test_external_edit_requires_review_then_another_sync(sync_state) -> None:
    store, provider, course, target = sync_state
    item = approved(store, course)
    send(store, provider)
    mapping = store.mapping(item.id, target.key)
    remote = provider.get(target, mapping["remote_id"])
    external = deepcopy(remote.payload)
    external["summary"] = "User edited in Calendar"
    provider.update(target, remote.id, external, remote.version)
    changed = revise(item, important=True)
    store.save_item(changed, item.revision)
    final = confirm(changed, course)
    store.save_item(final, changed.revision)
    assert send(store, provider)[0].status == "conflict"
    reviewed = inspect_conflict(store, provider, item.id)
    assert reviewed is not None
    assert reviewed.payload["summary"] == "User edited in Calendar"
    accept_remote_version(store, provider, item.id, reviewed)
    assert provider.get(target, remote.id) == reviewed  # resolution itself never writes
    assert preview(store, provider).operations[0].kind == "update"
    assert send(store, provider)[0].status == "success"
    assert "[Important]" in provider.get(target, remote.id).payload["summary"]


def test_missing_remote_requires_explicit_recreation_review(sync_state) -> None:
    store, provider, course, target = sync_state
    item = approved(store, course)
    send(store, provider)
    mapping = store.mapping(item.id, target.key)
    remote = provider.get(target, mapping["remote_id"])
    provider.delete(target, remote.id, remote.version)
    changed = revise(item, tags=("new",))
    store.save_item(changed, item.revision)
    final = confirm(changed, course)
    store.save_item(final, changed.revision)
    assert send(store, provider)[0].status == "conflict"
    accept_remote_version(store, provider, item.id, None)
    assert preview(store, provider).operations[0].kind == "create"
    assert send(store, provider)[0].status == "success"
    assert store.mapping(item.id, target.key)["remote_id"] != remote.id


def test_unrelated_event_and_changed_ownership_are_never_deleted(sync_state) -> None:
    store, provider, course, target = sync_state
    item = approved(store, course)
    send(store, provider)
    mapping = store.mapping(item.id, target.key)
    remote = provider.get(target, mapping["remote_id"])
    unowned = deepcopy(remote.payload)
    unowned.pop("extendedProperties")
    unrelated = provider.update(target, remote.id, unowned, remote.version)
    store.save_item(revise(item, review_status="removed"), item.revision)
    assert preview(store, provider).operations[0].kind == "delete"
    assert send(store, provider)[0].status == "conflict"
    with pytest.raises(Conflict, match="no longer owns"):
        accept_remote_version(store, provider, item.id, unrelated)
    assert provider.get(target, remote.id) == unrelated
    assert provider.calls["delete"] == 0


def test_deletion_changes_only_previewed_target(sync_state) -> None:
    store, provider, course, primary = sync_state
    item = approved(store, course)
    send(store, provider)
    first_id = store.mapping(item.id, primary.key)["remote_id"]
    other = select_target(store, provider, provider.calendars()[1].calendar_id)
    send(store, provider)
    other_id = store.mapping(item.id, other.key)["remote_id"]
    store.save_item(revise(item, review_status="removed"), item.revision)
    assert send(store, provider)[0].status == "success"
    assert provider.get(other, other_id) is None and provider.get(primary, first_id)
    select_target(store, provider, "primary")
    assert preview(store, provider).operations[0].kind == "delete"


def test_color_and_done_changes_update_same_event_after_confirmation(sync_state) -> None:
    store, provider, course, target = sync_state
    item = approved(store, course)
    send(store, provider)
    remote_id = store.mapping(item.id, target.key)["remote_id"]
    color = "11" if course.color != "11" else "10"
    custom = replace(course, color=color)
    store.update_course(custom, course)
    draft = store.item(item.id)
    changed = revise(draft, tags=("team",), important=True, done=True)
    store.save_item(changed, draft.revision)
    assert not preview(store, provider).operations
    final = confirm(changed, custom)
    store.save_item(final, changed.revision)
    send(store, provider)
    payload = provider.get(target, remote_id).payload
    assert payload["colorId"] == color and "[Done]" in payload["summary"]
    assert payload["reminders"]["overrides"] == []
    unfinished = revise(final, done=False)
    store.save_item(unfinished, final.revision)
    restored = confirm(unfinished, custom)
    store.save_item(restored, unfinished.revision)
    send(store, provider)
    assert provider.get(target, remote_id).payload["reminders"]["overrides"][0]["minutes"] == 1440
    assert provider.calls["create"] == 1


def test_process_interruption_after_write_recovers_durable_operation(sync_state, tmp_path: Path, monkeypatch) -> None:
    store, provider, course, target = sync_state
    item = approved(store, course)
    original_create = provider.create
    def interrupted(target, event_id, payload):
        saved = store.mapping(item.id, target.key)
        assert saved and saved["remote_id"] == event_id and saved["pending"]["kind"] == "create"
        original_create(target, event_id, payload)
        raise KeyboardInterrupt
    monkeypatch.setattr(provider, "create", interrupted)
    with pytest.raises(KeyboardInterrupt):
        send(store, provider)
    reopened = Store(tmp_path / "work.sqlite3")
    try:
        assert send(reopened, provider)[0].status == "success"
        assert provider.calls["create"] == 1 and not preview(reopened, provider).operations
    finally:
        reopened.close()


def test_revoked_access_preserves_pending_ids_for_reconnect(sync_state, monkeypatch) -> None:
    store, provider, course, target = sync_state
    first, second = approved(store, course, "First"), approved(store, course, "Second")
    original_get = provider.get
    def denied(target, event_id):
        raise ProviderError("Access revoked; reconnect")
    monkeypatch.setattr(provider, "get", denied)
    assert [o.status for o in send(store, provider)] == ["retry", "retry"]
    ids = [store.mapping(item.id, target.key)["remote_id"] for item in (first, second)]
    monkeypatch.setattr(provider, "get", original_get)
    assert [o.status for o in send(store, provider)] == ["success", "success"]
    assert [store.mapping(item.id, target.key)["remote_id"] for item in (first, second)] == ids
    assert provider.calls["create"] == 2
