"""Honest Sync results (#94), outside changes (#73), ownership (#93), robustness (#90, #119) and fault matrices."""

from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from faults import FaultProvider
import pytest

from syllabus_app.application import add_manual, weekly_view
from syllabus_app.domain import Course, confirm, revise
from syllabus_app.simulation import SimulatedProvider, validate_event
from syllabus_app.store import Store
from syllabus_app.sync import (
    NotFound,
    ProviderError,
    Throttled,
    accept_remote_version,
    check_calendar,
    execute,
    inspect_conflict,
    preview,
    same_payload,
    select_target,
    unrecorded_warning,
)
from syllabus_app.terminal import Terminal


@pytest.fixture
def state(tmp_path: Path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    provider = FaultProvider(tmp_path / "remote.sqlite3")
    target = select_target(store, provider, "primary")
    yield store, provider, course, target
    provider.close()
    store.close()


def approved(store, course, title="Report", day="2026-12-09", **fields):
    draft = add_manual(store, course, title, day, fields.pop("start", "18:00"), **fields)
    item = confirm(draft, course)
    store.save_item(item, draft.revision)
    return item


def send(store, provider):
    return execute(store, provider, preview(store, provider))


def edit(store, course, item, **changes):
    draft = revise(item, **changes)
    store.save_item(draft, item.revision)
    final = confirm(draft, course)
    store.save_item(final, draft.revision)
    return final


def remote_count(provider) -> int:
    return provider.db.execute("SELECT count(*) FROM events").fetchone()[0]


# --- honest outcomes (#94) --------------------------------------------------------------------------


def test_outcomes_name_what_happened_for_each_kind(state) -> None:
    store, provider, course, target = state
    item = approved(store, course)
    created = send(store, provider)[0]
    assert (created.status, created.message) == ("success", "Created in Google.")
    changed = edit(store, course, item, important=True)
    assert send(store, provider)[0].message == "Updated in Google."
    store.save_item(revise(changed, review_status="removed"), changed.revision)
    deleted = send(store, provider)[0]
    assert (deleted.status, deleted.message) == ("success", "Deleted in Google.")
    assert store.mapping(item.id, target.key)["outcome"] == "deleted"


def test_stale_cancel_is_never_reported_as_success_and_says_run_sync_again(state) -> None:
    store, provider, course, target = state
    item = approved(store, course)
    provider.fail = ("create", 1, "before")
    assert send(store, provider)[0].status == "retry"
    edit(store, course, item, title="Renamed")
    result = send(store, provider)[0]
    assert result.status == "cancelled" and "Nothing was sent" in result.message and "Sync again" in result.message
    assert remote_count(provider) == 0
    assert send(store, provider)[0].message == "Created in Google."  # the third run is the one that sends


def test_reconciled_update_that_landed_is_not_called_sent_when_the_item_has_since_changed(state) -> None:
    store, provider, course, target = state
    item = approved(store, course)
    send(store, provider)
    changed = edit(store, course, item, important=True)
    provider.fail = ("update", 1, "after")
    assert send(store, provider)[0].status == "retry"
    store.save_item(revise(changed, review_status="removed"), changed.revision)
    result = send(store, provider)[0]
    assert result.status == "reconciled" and "run Sync again" in result.message
    assert remote_count(provider) == 1  # the removal is only proposed by the NEXT preview
    assert send(store, provider)[0].message == "Deleted in Google." and remote_count(provider) == 0


def test_reconcile_that_matches_the_current_item_is_a_success_and_says_it_was_already_applied(state) -> None:
    store, provider, course, target = state
    approved(store, course)
    provider.fail = ("create", 1, "after")
    send(store, provider)
    result = send(store, provider)[0]
    assert result.status == "success" and "already in Google" in result.message


def test_reserved_deleted_id_is_not_reused_after_a_stale_cancel(state) -> None:
    """The create landed, its reply was lost, the event was deleted in Google, then the item was edited."""
    store, provider, course, target = state
    item = approved(store, course)
    provider.fail = ("create", 1, "after")
    send(store, provider)
    first_id = store.mapping(item.id, target.key)["remote_id"]
    landed = provider.get(target, first_id)
    provider.delete(target, first_id, landed.version)  # the student deleted it in Google
    edit(store, course, item, title="Renamed")
    assert send(store, provider)[0].status == "cancelled"
    result = send(store, provider)[0]
    assert result.status == "success"  # no conflict: a fresh ID was used
    assert store.mapping(item.id, target.key)["remote_id"] != first_id and remote_count(provider) == 1


def test_stale_cancel_of_a_create_that_never_reached_google_keeps_its_id(state) -> None:
    store, provider, course, target = state
    item = approved(store, course)
    provider.fail = ("create", 1, "before")
    send(store, provider)
    first_id = store.mapping(item.id, target.key)["remote_id"]
    edit(store, course, item, title="Renamed")
    send(store, provider)
    assert send(store, provider)[0].status == "success"
    assert store.mapping(item.id, target.key)["remote_id"] == first_id


# --- 404 is not "deleted" (#90) ----------------------------------------------------------------------


def test_a_single_404_for_an_event_this_app_made_is_retried_not_recorded_as_deleted(state) -> None:
    store, provider, course, target = state
    item = approved(store, course)
    send(store, provider)
    store.save_item(revise(store.item(item.id), review_status="removed"), store.item(item.id).revision)
    provider.inject("get", provider.count("get") + 1, NotFound("blip"))
    result = send(store, provider)[0]
    assert result.status == "retry" and "HTTP 404" in result.message
    mapping = store.mapping(item.id, target.key)
    assert mapping["deleted"] is False and mapping["pending"]["kind"] == "delete"
    assert remote_count(provider) == 1
    assert send(store, provider)[0].message.startswith("Deleted")  # the next Sync retries and converges
    assert remote_count(provider) == 0


# --- fault matrix: no duplicates, no lost work, no wrong deletions --------------------------------------

ERRORS = {
    "timeout": lambda: TimeoutError("lost"),
    "provider": lambda: ProviderError("HTTP 503"),
    "throttle": lambda: Throttled("HTTP 429"),
}


def converge(store, provider) -> None:
    for _ in range(4):
        if not preview(store, provider).operations:
            return
        send(store, provider)
    raise AssertionError("Sync did not converge")


@pytest.mark.parametrize("stage", ["before", "after"])
@pytest.mark.parametrize("error", ERRORS)
@pytest.mark.parametrize("nth", [1, 2, 3])
def test_create_faults_at_any_index_converge_without_duplicates(state, nth, error, stage) -> None:
    store, provider, course, target = state
    items = [approved(store, course, f"Task {n}") for n in range(3)]
    provider.inject("create", nth, ERRORS[error](), stage)
    send(store, provider)
    converge(store, provider)
    assert remote_count(provider) == 3
    ids = {store.mapping(i.id, target.key)["remote_id"] for i in items}
    assert len(ids) == 3 and {e.id for e in provider.app_events(target)} == ids
    expected_creates = 3 if stage == "after" else 4  # a lost reply is reconciled, a failed request repeated once
    assert provider.calls["create"] == expected_creates


@pytest.mark.parametrize("stage", ["before", "after"])
@pytest.mark.parametrize("kind", ["update", "delete"])
def test_update_and_delete_faults_converge_with_exactly_one_effect(state, kind, stage) -> None:
    store, provider, course, target = state
    item = approved(store, course)
    send(store, provider)
    changed = edit(store, course, item, important=True) if kind == "update" else None
    if kind == "delete":
        store.save_item(revise(item, review_status="removed"), item.revision)
    provider.inject(kind, 1, TimeoutError("lost"), stage)
    assert send(store, provider)[0].status == "retry"
    converge(store, provider)
    events = provider.app_events(target)
    if kind == "delete":
        assert not events
    else:
        assert len(events) == 1 and "[Important]" in events[0].payload["summary"]
    assert provider.calls[kind] == (1 if stage == "after" else 2)
    assert changed is None or store.mapping(item.id, target.key)["last_revision"] == changed.revision


def test_crash_mid_batch_then_restart_finishes_without_duplicates(state, tmp_path: Path) -> None:
    store, provider, course, target = state
    items = [approved(store, course, f"Task {n}") for n in range(3)]
    provider.inject("create", 2, KeyboardInterrupt(), "after")  # the process dies after the 2nd create applied
    with pytest.raises(KeyboardInterrupt):
        send(store, provider)
    reopened = Store(tmp_path / "work.sqlite3")
    restarted = SimulatedProvider(tmp_path / "remote.sqlite3")
    try:
        converge(reopened, restarted)
        assert len(restarted.app_events(target)) == 3
        assert all((reopened.mapping(i.id, target.key) or {}).get("last_revision") == i.revision for i in items)
    finally:
        restarted.close()
        reopened.close()


def test_batch_stops_after_repeated_throttling_and_the_next_sync_converges(state) -> None:
    store, provider, course, target = state
    items = [approved(store, course, f"Task {n}") for n in range(8)]
    for n in range(3, 9):
        provider.inject("create", n, Throttled("HTTP 429"))
    results = send(store, provider)
    assert [r.status for r in results] == ["success"] * 2 + ["retry"] * 6
    assert provider.calls["create"] == 2 + 3  # three throttled attempts, then nothing more is fired
    assert "Not attempted" in results[-1].message
    untouched = [store.mapping(i.id, target.key) for i in items[5:]]
    assert untouched == [None, None, None]  # the rest were never prepared, so nothing is pending
    converge(store, provider)
    assert remote_count(provider) == 8


# --- outside changes (#73) ---------------------------------------------------------------------------


def test_check_reports_an_event_deleted_outside_and_offers_recreation_with_a_fresh_id(state) -> None:
    store, provider, course, target = state
    keep, gone = approved(store, course, "Keep"), approved(store, course, "Gone")
    send(store, provider)
    old_id = store.mapping(gone.id, target.key)["remote_id"]
    provider.delete(target, old_id, provider.get(target, old_id).version)
    assert not preview(store, provider).operations  # without the check the loss is invisible (the bug)
    report = check_calendar(store, provider)
    assert [(f.title, f.kind) for f in report.findings] == [("Gone", "missing")] and report.checked == 2
    assert store.mapping(gone.id, target.key)["outcome"].startswith("conflict: deleted in Google")
    assert any(f.item.id == gone.id for f in week_view_failures(store, course))
    assert inspect_conflict(store, provider, gone.id) is None
    accept_remote_version(store, provider, gone.id, None)
    plan = preview(store, provider)
    assert [(op.kind, op.item_id) for op in plan.operations] == [("create", gone.id)]
    assert send(store, provider)[0].status == "success"
    assert store.mapping(gone.id, target.key)["remote_id"] != old_id and remote_count(provider) == 2
    assert store.mapping(keep.id, target.key)["outcome"] == "created" and not check_calendar(store, provider).findings


def week_view_failures(store, course):
    return weekly_view(store, datetime(2026, 12, 8, 12, tzinfo=UTC), "America/New_York").sync_failures


def test_check_reports_an_externally_edited_event_as_a_conflict_not_an_overwrite(state) -> None:
    store, provider, course, target = state
    item = approved(store, course)
    send(store, provider)
    remote_id = store.mapping(item.id, target.key)["remote_id"]
    remote = provider.get(target, remote_id)
    provider.external_edit(target, remote_id, {**remote.payload, "summary": "Moved by someone else"})
    finding = check_calendar(store, provider).findings[0]
    assert finding.kind == "changed" and "summary" in finding.detail
    assert provider.get(target, remote_id).payload["summary"] == "Moved by someone else"  # nothing was written
    edit(store, course, item, important=True)
    plan = preview(store, provider)  # the flagged edit blocks the change before anything is sent
    assert plan.operations == () and any("edited in Google" in w for w in plan.warnings)
    assert send(store, provider) == []  # no overwrite without review
    assert provider.get(target, remote_id).payload["summary"] == "Moved by someone else"


def test_unchanged_events_cost_one_list_call_and_no_per_event_reads(state) -> None:
    store, provider, course, target = state
    for n in range(5):
        approved(store, course, f"Task {n}")
    send(store, provider)
    gets = provider.reads["get"]
    report = check_calendar(store, provider)
    assert report.checked == 5 and not report.findings
    assert provider.reads["app_events"] >= 1 and provider.reads["get"] == gets
    before = provider.reads["app_events"]
    check_calendar(store, provider)
    assert provider.reads["app_events"] == before + 1


def test_check_skips_pending_removed_and_already_deleted_items(state) -> None:
    store, provider, course, target = state
    pending, removed = approved(store, course, "Pending"), approved(store, course, "Removed")
    send(store, provider)
    store.save_item(revise(removed, review_status="removed"), removed.revision)
    remote_id = store.mapping(removed.id, target.key)["remote_id"]
    provider.delete(target, remote_id, provider.get(target, remote_id).version)
    edit(store, course, pending, important=True)
    provider.fail = ("update", 1, "before")
    send(store, provider)
    assert store.mapping(pending.id, target.key)["pending"]
    assert not check_calendar(store, provider).findings


def test_check_failure_is_a_provider_error_and_writes_nothing(state) -> None:
    store, provider, course, target = state
    item = approved(store, course)
    send(store, provider)
    before = store.mapping(item.id, target.key)
    provider.inject("app_events", provider.reads["app_events"] + 1, ProviderError("offline"))
    with pytest.raises(ProviderError):
        check_calendar(store, provider)
    assert store.mapping(item.id, target.key) == before


def test_sync_menu_runs_the_explicit_check_and_prints_what_changed(state) -> None:
    store, provider, course, target = state
    item = approved(store, course)
    send(store, provider)
    remote_id = store.mapping(item.id, target.key)["remote_id"]
    provider.delete(target, remote_id, provider.get(target, remote_id).version)
    output: list[str] = []
    prompts: list[str] = []

    def read(prompt: str) -> str:
        prompts.append(prompt)
        return ""

    Terminal(store, provider, read=read, write=output.append).sync()
    text = "\n".join(output)
    assert "Changed outside the app: Report - deleted in Google" in text and "Review remote conflict" in text
    assert "deleted in Google" in text.split("Needs attention before sending:")[1]


# --- ownership and copies (#93) ---------------------------------------------------------------------


def test_new_events_carry_a_stable_workspace_identifier_that_never_causes_updates(state) -> None:
    store, provider, course, target = state
    item = approved(store, course)
    send(store, provider)
    remote = provider.app_events(target)[0]
    private = remote.payload["extendedProperties"]["private"]
    assert private["workspace"] == store.setting("workspace_id") and private["item"] == item.id
    assert not preview(store, provider).operations
    older = deepcopy(store.mapping(item.id, target.key))
    older["last_payload"]["extendedProperties"]["private"].pop("workspace")  # events made before this change
    store.save_mapping(item.id, target.key, older, store.mapping(item.id, target.key))
    assert not preview(store, provider).operations


def test_first_sync_warns_when_the_calendar_already_holds_unrecorded_app_events(state, tmp_path: Path) -> None:
    store, provider, course, target = state
    approved(store, course)
    send(store, provider)
    other = Store(tmp_path / "second-computer.sqlite3")
    other.add_course(course)
    try:
        select_target(other, provider, "primary")
        approved(other, course, "Another")
        warnings = preview(other, provider).warnings
        assert any("already exist on this calendar" in w and "not recorded" in w for w in warnings)
        assert "already exist" in (unrecorded_warning(other, provider, target) or "")
        send(other, provider)
        assert not any("not recorded" in w for w in preview(other, provider).warnings)  # only before the first Sync
    finally:
        other.close()


# --- robustness to server normalisation (#119) -------------------------------------------------------


def test_a_server_that_trims_and_cleans_text_still_converges_to_sent(state) -> None:
    store, provider, course, target = state

    def sloppy(payload):
        payload["description"] = payload["description"].rstrip() + "\r\n"
        payload["summary"] = payload["summary"].strip()
        return payload

    provider.normalize = sloppy
    item = approved(store, course)
    assert send(store, provider)[0].status == "success"
    assert not preview(store, provider).operations and not check_calendar(store, provider).findings
    edit(store, course, item, important=True)
    assert send(store, provider)[0].status == "success"
    assert not preview(store, provider).operations
    assert store.mapping(item.id, target.key)["pending"] is None


def test_cosmetic_text_differences_are_equal_but_real_changes_are_not() -> None:
    base = {"summary": "A", "description": "x\ny"}
    assert same_payload(base, {"summary": " A ", "description": "x \r\ny\n\x07"})
    assert not same_payload(base, {"summary": "A", "description": "x\nz"})
    assert same_payload({**base, "transparency": "opaque", "visibility": "private"}, base)


# --- the simulation enforces Google's rules (#119) ---------------------------------------------------


def test_simulation_rejects_what_google_rejects_and_reserves_deleted_ids(state) -> None:
    store, provider, course, target = state
    approved(store, course)
    send(store, provider)
    remote = provider.app_events(target)[0]
    payload = remote.payload
    for bad in (
        {**payload, "colorId": "99"},
        {**payload, "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 40321}]}},
        {**payload, "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 1}] * 6}},
        {**payload, "start": {"dateTime": "2026-12-09T18:00:00-05:00", "timeZone": "Not/AZone"}},
        {**payload, "start": {"date": "2026-12-09"}},  # mixed all-day and timed
        {**payload, "summary": "x" * 1025},
        {**payload, "extendedProperties": {}},
    ):
        with pytest.raises(ProviderError, match="rejected"):
            validate_event(bad)
    with pytest.raises(ProviderError, match="invalid event ID"):
        provider.create(target, "UPPER-case", payload)
    provider.delete(target, remote.id, remote.version)
    from syllabus_app.sync import Conflict

    with pytest.raises(Conflict, match="reserved"):
        provider.create(target, remote.id, payload)
    assert provider.get(target, remote.id) is None  # a cancelled stub
    with pytest.raises(NotFound):
        provider.get(target, "neverexisted0")


def test_simulated_calendars_have_a_zone_so_clear_uses_the_local_day(state) -> None:
    store, provider, course, target = state
    assert target.timezone == "America/New_York"
