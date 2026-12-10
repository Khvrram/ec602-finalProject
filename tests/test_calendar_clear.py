"""Calendar cleanup scope, confirmation, recovery and ordinary Sync behavior."""

from copy import deepcopy
from dataclasses import replace
from datetime import date
from pathlib import Path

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
    provider.insert_foreign(target, "orphaned-workspace-event", orphan)
    unrelated = deepcopy(orphan)
    unrelated.pop("extendedProperties")
    provider.insert_foreign(target, "unrelated", unrelated)
    other = select_target(store, provider, provider.calendars()[1].calendar_id)
    execute(store, provider, preview(store, provider))
    other_events = deepcopy(provider.app_events(other))
    select_target(store, provider, "primary")
    plan = preview_clear(store, provider, date(2026, 12, 9))
    assert len(plan.job["events"]) == 3 and provider.deletes == 0
    assert [o["id"] for o in plan.orphans] == ["orphaned-workspace-event"]  # never selected by default
    output = []
    ui = Terminal(store, provider, read=lambda _: "", write=output.append)
    assert ui.clear_calendar(date(2026, 12, 9)) == 2
    assert "2026-12-09T19:00-05:00" in "\n".join(output)
    assert all(r.status == "deleted" for r in execute_clear(store, provider, plan))
    assert {e.id for e in provider.app_events(target)} == {
        "unrelated",
        "orphaned-workspace-event",
        store.mapping(future.id, target.key)["remote_id"],
    }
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
    ui = Terminal(
        store, provider, read=lambda _: f"DELETE {target.calendar_id} THROUGH 2026-12-09", write=lambda _: None
    )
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
        assert not store.db.in_transaction  # no write lock is held during provider I/O
        plan = preview_clear(other, provider, date(2026, 12, 9))
        assert any("Another run is deleting" in warning for warning in plan.warnings)
        assert execute_clear(other, provider, plan, cancel=True) == []  # the in-flight deletion is not touched
        original(target, event_id, version)

    monkeypatch.setattr(provider, "delete", concurrent_cancel)
    try:
        assert execute_clear(store, provider, preview_clear(store, provider, date(2026, 12, 9)))[0].status == "deleted"
        assert not preview(other, provider).operations and provider.deletes == 1
    finally:
        other.close()


# --- ownership groups (#93) -------------------------------------------------------------------------------


def test_clear_selects_mapped_events_and_lists_copies_and_other_workspaces_separately(workspace) -> None:
    store, provider, course, target = workspace
    real = add_sent(store, provider, course, "Real", "2026-12-08")
    boundary = add_sent(store, provider, course, "Boundary", "2026-12-09")
    add_sent(store, provider, course, "Future", "2026-12-10")
    mapped_remote = provider.get(target, store.mapping(real.id, target.key)["remote_id"])
    payload = deepcopy(mapped_remote.payload)
    private = payload["extendedProperties"]["private"]
    provider.insert_foreign(target, "usercopy0", {**deepcopy(payload), "summary": "Copy of real"})
    unknown = deepcopy(payload)
    unknown["extendedProperties"]["private"].update(item=new_id(), workspace=private["workspace"])
    provider.insert_foreign(target, "orphanvalid", {**unknown, "summary": "Orphan"})
    elsewhere = deepcopy(unknown)
    elsewhere["extendedProperties"]["private"].update(item=new_id(), workspace="another-workspace")
    provider.insert_foreign(target, "otherworkspace", {**elsewhere, "summary": "Other workspace"})
    foreign = deepcopy(payload)
    foreign.pop("extendedProperties")
    provider.insert_foreign(target, "plainforeign", foreign)
    forged = deepcopy(payload)
    forged["extendedProperties"]["private"]["item"] = "../forged"
    provider.insert_foreign(target, "forgedid00", {**forged, "summary": "Forged"})
    plan = preview_clear(store, provider, date(2026, 12, 9))
    mapped_ids = {e["remote"]["id"] for e in plan.job["events"]}
    assert mapped_ids == {
        store.mapping(real.id, target.key)["remote_id"],
        store.mapping(boundary.id, target.key)["remote_id"],
    }
    assert all(e["group"] == "mapped" for e in plan.job["events"])
    reasons = {o["id"]: o["reason"] for o in plan.orphans}
    assert set(reasons) == {"usercopy0", "orphanvalid", "otherworkspace"}
    assert "copy of a synced event" in reasons["usercopy0"]
    assert "not recorded" in reasons["orphanvalid"] and "different workspace" in reasons["otherworkspace"]
    assert any("Forged" in w for w in plan.warnings)
    results = execute_clear(store, provider, plan)
    assert [r.status for r in results] == ["deleted", "deleted"]
    left = {e.id for e in provider.app_events(target)}
    assert {"usercopy0", "orphanvalid", "otherworkspace", "plainforeign"} <= left


def test_orphans_are_deleted_only_when_selected_explicitly(workspace) -> None:
    store, provider, course, target = workspace
    add_sent(store, provider, course)
    payload = deepcopy(provider.app_events(target)[0].payload)
    payload["extendedProperties"]["private"]["item"] = new_id()
    provider.insert_foreign(target, "orphanvalid", payload)
    plan = preview_clear(store, provider, date(2026, 12, 9), frozenset({"orphanvalid"}))
    assert {e["group"] for e in plan.job["events"]} == {"mapped", "unrecorded"} and not plan.orphans
    assert {r.status for r in execute_clear(store, provider, plan)} == {"deleted"}
    assert not provider.app_events(target)
    # An ID that is not an eligible orphan cannot be smuggled in.
    other = preview_clear(store, provider, date(2026, 12, 9), frozenset({"plainforeign", "nonexistent"}))
    assert not other.job["events"]


def test_terminal_asks_before_selecting_orphans_and_enter_keeps_them(workspace) -> None:
    store, provider, course, target = workspace
    add_sent(store, provider, course)
    payload = deepcopy(provider.app_events(target)[0].payload)
    payload["extendedProperties"]["private"]["item"] = new_id()
    provider.insert_foreign(target, "orphanvalid", payload)
    phrase = f"DELETE {target.calendar_id} THROUGH 2026-12-09"
    prompts: list[str] = []

    def answers(*replies: str):
        queue = iter(replies)
        return lambda prompt: (prompts.append(prompt), next(queue))[1]

    output: list[str] = []
    Terminal(store, provider, read=answers("", phrase), write=output.append).clear_calendar(date(2026, 12, 9))
    assert "NOT SELECTED" in "\n".join(output) and "orphanvalid" in "\n".join(output)
    assert {e.id for e in provider.app_events(target)} == {"orphanvalid"}  # Enter did not select the orphan
    assert "the 1 NOT SELECTED event(s) will not be deleted" in "".join(output)
    add_sent(store, provider, course, "Second")
    Terminal(store, provider, read=answers("yes", phrase), write=output.append).clear_calendar(date(2026, 12, 9))
    assert not provider.app_events(target)


# --- resume, locking and blockers (#120) --------------------------------------------------------------------


class RenamedCalendar(Calendar):
    name: str | None = None
    timezone: str = "America/New_York"

    def calendars(self):
        return [replace(t, name=self.name or t.name, timezone=self.timezone) for t in super().calendars()]


@pytest.fixture
def renamable(tmp_path: Path):
    store = Store(tmp_path / "work.sqlite3")
    provider = RenamedCalendar(tmp_path / "calendar.sqlite3")
    course = Course.create("CLEAR TEST", "Fall", 2026, "America/New_York")
    store.add_course(course)
    target = select_target(store, provider, "primary")
    yield store, provider, course, target
    provider.close()
    store.close()


def interrupted_clear(store, provider, course, target):
    item = add_sent(store, provider, course)
    provider.failure = "before"
    assert execute_clear(store, provider, preview_clear(store, provider, date(2026, 12, 9)))[0].status == "retry"
    return item


def test_an_unfinished_clear_resumes_after_the_calendar_is_renamed(renamable) -> None:
    store, provider, course, target = renamable
    item = interrupted_clear(store, provider, course, target)
    provider.name = "Renamed in Google"
    resume = preview_clear(store, provider, date(2026, 1, 1))
    assert resume.target.name == "Renamed in Google" and resume.job["target"]["name"] == "Renamed in Google"
    assert [r.status for r in execute_clear(store, provider, resume)] == ["deleted"]
    assert store.clear_job(target.key) is None and store.mapping(item.id, target.key)["deleted"]


def test_a_time_zone_change_blocks_resume_with_a_clear_message_but_cancel_still_works(renamable) -> None:
    store, provider, course, target = renamable
    interrupted_clear(store, provider, course, target)
    provider.timezone = "America/Los_Angeles"
    resume = preview_clear(store, provider, date(2026, 1, 1))
    assert any("time zone changed" in w and "Cancel" in w for w in resume.warnings)
    with pytest.raises(StaleState, match="time zone changed"):
        execute_clear(store, provider, resume)
    assert provider.deletes == 1  # only the earlier failed attempt
    assert [r.status for r in execute_clear(store, provider, resume, cancel=True)] == ["cancelled"]
    assert store.clear_job(target.key) is None
    assert not preview_clear(store, provider, date(2026, 12, 9)).previous  # a fresh preview works again


def test_no_database_write_transaction_is_open_during_any_provider_call(workspace) -> None:
    store, provider, course, target = workspace
    add_sent(store, provider, course, "One", "2026-12-08")
    add_sent(store, provider, course, "Two", "2026-12-09")
    seen: list[str] = []
    for name in ("get", "delete"):
        original = getattr(provider, name)

        def guarded(*args, _original=original, _name=name):
            assert not store.db.in_transaction, f"a transaction was open during {_name}"
            seen.append(_name)
            return _original(*args)

        setattr(provider, name, guarded)
    assert [r.status for r in execute_clear(store, provider, preview_clear(store, provider, date(2026, 12, 9)))] == [
        "deleted"
    ] * 2
    assert seen.count("delete") == 2 and seen.count("get") == 4  # read, delete, verify for each event


def test_a_crashed_run_is_resumable_only_after_its_lease_expires(workspace, monkeypatch) -> None:
    store, provider, course, target = workspace
    add_sent(store, provider, course)
    clock = [1000.0]
    provider.failure = "interrupt"
    plan = preview_clear(store, provider, date(2026, 12, 9))
    with pytest.raises(KeyboardInterrupt):
        execute_clear(store, provider, plan, clock=lambda: clock[0])
    # Ctrl+C released the lease at once, so a normal resume works.
    assert store.clear_job(target.key)["events"][0]["status"] == "retry"
    # A hard kill cannot release it: simulate by writing the in-flight state directly.
    job = store.clear_job(target.key)
    crashed = deepcopy(job)
    crashed["events"][0].update(status="deleting", lease_until=clock[0] + 120)
    store.advance_clear_job(target.key, crashed, job)
    early = preview_clear(store, provider, date(2026, 12, 9), clock=lambda: clock[0] + 10)
    assert any("Another run is deleting" in w for w in early.warnings) and execute_clear(store, provider, early) == []
    clock[0] += 500
    late = preview_clear(store, provider, date(2026, 12, 9), clock=lambda: clock[0])
    assert late.job["events"][0]["status"] == "retry" and not any("Another run" in w for w in late.warnings)
    assert [r.status for r in execute_clear(store, provider, late)] == ["deleted"]


def test_pending_sync_blocker_is_shown_before_the_confirmation_phrase_is_requested(workspace) -> None:
    store, provider, course, target = workspace
    item = add_sent(store, provider, course)
    mapping = store.mapping(item.id, target.key)
    store.save_mapping(item.id, target.key, {**mapping, "pending": {"kind": "update"}}, mapping)
    assert preview_clear(store, provider, date(2026, 12, 9)).blocker
    prompts: list[str] = []
    output: list[str] = []

    def read(prompt: str) -> str:
        prompts.append(prompt)
        return ""

    result = Terminal(store, provider, read=read, write=output.append).clear_calendar(date(2026, 12, 9))
    assert result == 1 and prompts == [] and "pending Sync operations" in "\n".join(output)
    assert not any("DELETE" in line for line in output if line.startswith("  DELETE"))
    assert provider.deletes == 0


def test_throttled_deletes_stop_the_batch_and_leave_the_rest_pending(workspace) -> None:
    from syllabus_app.sync import Throttled

    store, provider, course, target = workspace
    for n in range(6):
        add_sent(store, provider, course, f"Event {n}", f"2026-12-0{n + 1}")
    attempts = []

    def throttled(*args):
        attempts.append(args[1])
        raise Throttled("Google Calendar HTTP 429. Wait.")

    provider.delete = throttled
    results = execute_clear(store, provider, preview_clear(store, provider, date(2026, 12, 9)))
    assert [r.status for r in results] == ["retry"] * 6 and len(attempts) == 3
    assert "Not attempted" in results[-1].message
    statuses = [e["status"] for e in store.clear_job(target.key)["events"]]
    assert statuses == ["retry"] * 3 + ["pending"] * 3


# --- unattended confirmation policy (#120) ------------------------------------------------------------------


def test_there_is_no_flag_that_skips_the_typed_confirmation(monkeypatch, capsys) -> None:
    import sys
    from syllabus_app import terminal

    for flag in ("--yes", "--force", "--confirm"):
        monkeypatch.setattr(sys, "argv", ["syllabus-calendar", "--clear-through", "2026-12-09", flag])
        with pytest.raises(SystemExit) as caught:
            terminal.main()
        assert caught.value.code == 2
    capsys.readouterr()


def test_piped_input_is_the_typed_confirmation_and_only_the_exact_phrase_counts(tmp_path: Path, monkeypatch) -> None:
    """Policy: no flag bypasses the prompt, but the exact phrase may be piped like any typed line."""
    from syllabus_app import terminal

    store = Store(tmp_path / "work.sqlite3")
    provider = Calendar(tmp_path / "simulation.sqlite3")
    course = Course.create("CLEAR TEST", "Fall", 2026, "America/New_York")
    store.add_course(course)
    target = select_target(store, provider, "primary")
    add_sent(store, provider, course)
    store.close()
    provider.close()
    for line, remaining in (("yes please", 1), (f"DELETE {target.calendar_id} THROUGH 2026-12-09", 0)):

        def factory(store, provider, *, line=line, **kwargs):
            return Terminal(store, provider, read=lambda _prompt: line, **kwargs)

        terminal.run_session(
            tmp_path, simulate=True, clear_through=date(2026, 12, 9), terminal_factory=factory, write=lambda _: None
        )
        check = SimulatedProvider(tmp_path / "simulation.sqlite3")
        try:
            assert len(check.app_events(target)) == remaining
        finally:
            check.close()
