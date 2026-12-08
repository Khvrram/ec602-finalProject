"""Calendar failure/recovery tests use synthetic accounts and an in-memory API."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest
from google.auth.transport.requests import AuthorizedSession
from requests import Timeout

from scripts import google_proof as proof

NOW = datetime(2026, 12, 8, 15, 0, tzinfo=UTC)


class FakeCalendar:
    def __init__(self) -> None:
        self.primary = {"id": "student@example.test", "primary": True, "accessRole": "owner",
                        "timeZone": "America/New_York", "summary": "Student", "colorId": "8"}
        self.entries = [self.primary]
        self.events: dict[str, proof.JsonObject] = {"unrelated": {"id": "unrelated", "etag": '"original"'}}
        self.writes: list[tuple[str, str, proof.JsonObject | None]] = []
        self.version = 0
        self.lose_next_insert = False
        self.race_next_patch = False
        self.lose_next_write: str | None = None

    def call(
        self, method: str, path: str, *, params: dict[str, str] | None = None,
        body: proof.JsonObject | None = None, etag: str | None = None,
    ) -> proof.JsonObject:
        if path == "/users/me/calendarList":
            assert method == "GET"
            return {"items": deepcopy(self.entries)}
        if path == "/colors":
            return {"event": {"1": {}, "2": {}, "3": {}}}
        assert path.startswith("/calendars/")
        if path.endswith("/events") and method == "GET":
            assert params and params["fields"] == "items(id,etag),nextPageToken"
            return {"items": [{"id": e["id"], "etag": e["etag"]} for e in self.events.values()
                              if e.get("status") != "cancelled"]}
        event_id = path.rsplit("/", 1)[-1]
        if method == "GET":
            if event_id not in self.events:
                raise proof.ApiError(404)
            return deepcopy(self.events[event_id])
        self.writes.append((method, path, deepcopy(body)))
        self.version += 1
        if method == "POST":
            assert body is not None and path.endswith("/events")
            event_id = body["id"]
            if event_id in self.events:
                raise proof.ApiError(409)
            self.events[event_id] = deepcopy(body) | {"etag": f'"{self.version}"'}
            if self.lose_next_insert:
                self.lose_next_insert = False
                raise proof.ProofError("Simulated network timeout after Google accepted the insert")
        else:
            if self.race_next_patch and method == "PATCH":
                self.race_next_patch = False
                self.events[event_id]["etag"] = '"external-write"'
            if etag != self.events[event_id]["etag"]:
                raise proof.ApiError(412)
            if method == "PATCH":
                assert body is not None
                self.events[event_id].update(body)
                self.events[event_id]["etag"] = f'"{self.version}"'
            else:
                assert method == "DELETE"
                self.events[event_id]["status"] = "cancelled"
        if self.lose_next_write == method:
            self.lose_next_write = None
            raise proof.ProofError("Simulated response loss after accepted write")
        return deepcopy(self.events[event_id]) if method != "DELETE" else {}


def make_run(api: FakeCalendar) -> proof.ProofRun:
    return proof.prepare(api, "primary", NOW)


def test_readonly_prepare_and_roundtrip_do_not_touch_unrelated_events(tmp_path: Path) -> None:
    api = FakeCalendar()
    run = make_run(api)
    path = tmp_path / "run.json"
    assert api.writes == []
    assert run.calendar_id == "student@example.test" and run.calendar_id != "primary"

    def checkpoint() -> None:
        proof.save_run(path, run)

    proof.apply_run(api, run, checkpoint, NOW)
    assert [e.status for e in run.events] == ["updated", "updated"]
    assert path.is_file() and proof.read_run(path) == run
    writes_before = deepcopy(api.writes)
    proof.apply_run(api, run, checkpoint, NOW)
    proof.verify_run(api, run, checkpoint)
    assert api.writes == writes_before
    proof.cleanup_run(api, run, checkpoint)
    deleted_writes = deepcopy(api.writes)
    proof.cleanup_run(api, run, checkpoint)
    assert api.writes == deleted_writes
    assert all(e.status == "deleted" for e in run.events)
    assert api.events["unrelated"] == {"id": "unrelated", "etag": '"original"'}
    assert api.primary["colorId"] == "8"
    assert run.checks["calendar_settings_preserved"] and run.checks["unrelated_versions_preserved"]
    for method, _, body in api.writes:
        if method == "POST":
            assert body and "attendees" not in body
            assert body["visibility"] == "private" and body["transparency"] == "transparent"


def test_missing_local_checkpoint_prevents_any_insert() -> None:
    api = FakeCalendar()

    def failed_save() -> None:
        raise OSError("disk full")

    with pytest.raises(OSError, match="disk full"):
        proof.apply_run(api, make_run(api), failed_save, NOW)
    assert api.writes == []


def test_lost_insert_response_recovers_same_id_after_restart(tmp_path: Path) -> None:
    api = FakeCalendar()
    run = make_run(api)
    path = tmp_path / "pending.json"
    api.lose_next_insert = True
    with pytest.raises(proof.ProofError, match="network timeout"):
        proof.apply_run(api, run, lambda: proof.save_run(path, run), NOW)
    restarted = proof.read_run(path)
    assert restarted.events[0].status == "planned"
    assert restarted.events[0].event_id in api.events
    proof.apply_run(api, restarted, lambda: proof.save_run(path, restarted), NOW)
    assert len([w for w in api.writes if w[0] == "POST"]) == 2
    assert len([e for e in api.events if e != "unrelated"]) == 2


def test_partial_batch_then_lost_response_only_resumes_pending_work(tmp_path: Path) -> None:
    api = FakeCalendar()
    run = make_run(api)
    path = tmp_path / "pending.json"
    checkpoint = lambda: proof.save_run(path, run)
    with pytest.raises(proof.InterruptedProof, match="first completed"):
        proof.apply_run(api, run, checkpoint, NOW, interrupt_after_first=True)
    assert [e.status for e in run.events] == ["updated", "planned"]
    first_etag = api.events[run.events[0].event_id]["etag"]
    with pytest.raises(proof.InterruptedProof, match="lost insert response"):
        proof.apply_run(api, run, checkpoint, NOW, lose_insert_response=True)
    proof.apply_run(api, run, checkpoint, NOW)
    assert api.events[run.events[0].event_id]["etag"] == first_etag
    assert len([w for w in api.writes if w[0] == "POST"]) == 2


@pytest.mark.parametrize("operation", ["apply", "cleanup"])
@pytest.mark.parametrize("change", ["marker", "attendee"])
def test_refuses_unowned_events_or_added_guests(operation: str, change: str) -> None:
    api = FakeCalendar()
    run = make_run(api)
    event = run.events[0]
    remote: proof.JsonObject = proof.event_body(run, event, False) | {"etag": '"foreign"'}
    if change == "marker":
        remote["extendedProperties"]["private"]["run"] = "someone-else"
    else:
        remote["attendees"] = [{"email": "guest@example.test"}]
    api.events[event.event_id] = remote
    with pytest.raises(proof.ProofError, match="ownership or attendee"):
        if operation == "apply":
            proof.apply_run(api, run, lambda: None, NOW)
        else:
            proof.cleanup_run(api, run, lambda: None)
    assert api.writes == []


def test_concurrent_remote_change_uses_conditional_update() -> None:
    api = FakeCalendar()
    run = make_run(api)
    api.race_next_patch = True
    with pytest.raises(proof.ApiError) as caught:
        proof.apply_run(api, run, lambda: None, NOW)
    assert caught.value.status == 412
    assert "updated" not in api.events[run.events[0].event_id]["summary"]
    assert run.events[1].event_id not in api.events


def test_external_edit_blocks_updates_and_cleanup() -> None:
    api = FakeCalendar()
    run = make_run(api)
    proof.apply_run(api, run, lambda: None, NOW)
    api.events[run.events[0].event_id].update(summary="A manual correction", etag='"edited"')
    before = deepcopy(api.writes)
    with pytest.raises(proof.ProofError, match="changed outside"):
        proof.apply_run(api, run, lambda: None, NOW)
    with pytest.raises(proof.ProofError, match="changed before cleanup"):
        proof.cleanup_run(api, run, lambda: None)
    assert api.writes == before


def test_missing_previously_created_event_is_not_recreated() -> None:
    api = FakeCalendar()
    run = make_run(api)
    proof.apply_run(api, run, lambda: None, NOW)
    del api.events[run.events[0].event_id]
    before = deepcopy(api.writes)
    with pytest.raises(proof.ProofError, match="previously recorded event is missing"):
        proof.apply_run(api, run, lambda: None, NOW)
    assert api.writes == before


def test_unmanaged_external_field_cannot_reset_the_cleanup_version() -> None:
    api = FakeCalendar()
    run = make_run(api)
    proof.apply_run(api, run, lambda: None, NOW)
    event = run.events[0]
    recorded_etag = event.etag
    api.events[event.event_id].update(location="User-added room", etag='"edited-location"')
    with pytest.raises(proof.ProofError, match="changed outside"):
        proof.apply_run(api, run, lambda: None, NOW)
    with pytest.raises(proof.ProofError, match="does not match"):
        proof.verify_run(api, run, lambda: None)
    assert event.etag == recorded_etag
    with pytest.raises(proof.ProofError, match="changed before cleanup"):
        proof.cleanup_run(api, run, lambda: None)


def test_account_switch_and_readonly_calendar_stop_before_writes() -> None:
    api = FakeCalendar()
    run = make_run(api)
    api.entries = [api.primary | {"primary": False}, api.primary | {"id": "different@example.test"}]
    with pytest.raises(proof.ProofError, match="account differs"):
        proof.apply_run(api, run, lambda: None, NOW)
    assert api.writes == []
    api.entries = [api.primary | {"accessRole": "reader"}]
    with pytest.raises(proof.ProofError, match="permission"):
        make_run(api)


def test_unrelated_change_is_reported_without_writing_it() -> None:
    api = FakeCalendar()
    run = make_run(api)
    api.events["unrelated"]["etag"] = '"changed-by-user"'
    with pytest.raises(proof.ProofError, match="unrelated event versions changed"):
        proof.apply_run(api, run, lambda: None, NOW)
    assert run.checks["unrelated_versions_preserved"] is False
    assert not any(path.endswith("/unrelated") for _, path, _ in api.writes)


@pytest.mark.parametrize("now", [
    datetime(2026, 3, 8, 6, 45, tzinfo=UTC),
    datetime(2026, 11, 1, 5, 55, tzinfo=UTC),
])
def test_all_day_exclusive_end_and_timed_duration_across_dst(now: datetime) -> None:
    run = proof.prepare(FakeCalendar(), "primary", now)
    all_day = proof.event_body(run, run.events[0], True)
    assert datetime.fromisoformat(all_day["end"]["date"]) - datetime.fromisoformat(all_day["start"]["date"]) == timedelta(days=1)
    timed = proof.event_body(run, run.events[1], True)
    assert datetime.fromisoformat(timed["end"]["dateTime"]) - datetime.fromisoformat(timed["start"]["dateTime"]) == timedelta(minutes=15)
    assert timed["reminders"] == {"useDefault": False, "overrides": [{"method": "popup", "minutes": 1}]}


def test_past_reminder_is_not_inserted() -> None:
    api = FakeCalendar()
    run = make_run(api)
    with pytest.raises(proof.ProofError, match="too close or past"):
        proof.apply_run(api, run, lambda: None, NOW + timedelta(minutes=10))
    assert len([w for w in api.writes if w[0] == "POST"]) == 1
    assert run.events[1].event_id not in api.events


def test_invalid_saved_state_and_run_path_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(proof.ProofError):
        proof.run_path("../../unrelated")
    path = tmp_path / "broken.json"
    path.write_text('{"schema": 99}', encoding="utf-8")
    with pytest.raises(proof.ProofError, match="missing or invalid"):
        proof.read_run(path)


def test_http_boundary_hides_private_error_content_and_uses_bounded_requests() -> None:
    calls: list[dict[str, Any]] = []

    class Session:
        def request(self, method: str, url: str, **kwargs: Any) -> Any:
            calls.append(kwargs)
            raise Timeout("private account data must not reach logs")

    api = proof.GoogleApi(cast(AuthorizedSession, Session()))
    with pytest.raises(proof.ProofError) as caught:
        api.call("POST", "/calendars/test/events", body={"id": "synthetic"})
    assert "private account data" not in str(caught.value)
    assert calls[0]["allow_redirects"] is False and calls[0]["timeout"] == (10, 30)


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
def test_uncertain_updates_and_deletions_reconcile_without_repeating_writes(method: str) -> None:
    api = FakeCalendar()
    run = make_run(api)
    if method == "DELETE":
        proof.apply_run(api, run, lambda: None, NOW)
    api.lose_next_write = method
    with pytest.raises(proof.ProofError, match="response loss"):
        if method == "PATCH":
            proof.apply_run(api, run, lambda: None, NOW)
        else:
            proof.cleanup_run(api, run, lambda: None)
    if method == "PATCH":
        proof.apply_run(api, run, lambda: None, NOW)
    else:
        proof.cleanup_run(api, run, lambda: None)
    assert len([w for w in api.writes if w[0] == method]) == 2


@pytest.mark.parametrize("status", [401, 403, 429, 302])
def test_http_errors_hide_response_details_and_keep_preconditions(status: int) -> None:
    calls: list[dict[str, Any]] = []

    class Response:
        status_code = status

        def json(self) -> Any:
            pytest.fail("Do not inspect or log private error response bodies")

    class Session:
        def request(self, method: str, url: str, **kwargs: Any) -> Response:
            calls.append(kwargs)
            return Response()

    api = proof.GoogleApi(cast(AuthorizedSession, Session()))
    with pytest.raises(proof.ApiError) as caught:
        api.call("PATCH", "/calendars/test/events/synthetic", body={}, etag='"previous"')
    assert caught.value.status == status
    assert calls[0]["headers"] == {"If-Match": '"previous"'}


@pytest.mark.parametrize("repeat_token", [False, True])
def test_primary_selection_reads_later_calendar_pages_and_detects_loops(repeat_token: bool) -> None:
    class PagedCalendar(FakeCalendar):
        def call(
            self, method: str, path: str, *, params: dict[str, str] | None = None,
            body: proof.JsonObject | None = None, etag: str | None = None,
        ) -> proof.JsonObject:
            assert method == "GET" and path == "/users/me/calendarList"
            if not params or "pageToken" not in params:
                return {"items": [], "nextPageToken": "page-two"}
            if repeat_token:
                return {"items": [], "nextPageToken": "page-two"}
            return {"items": [self.primary]}

    api = PagedCalendar()
    if repeat_token:
        with pytest.raises(proof.ProofError, match="pagination token"):
            proof.calendars(api)
    else:
        account, selected = proof.select_calendar(proof.calendars(api), "primary")
        assert account == selected["id"] == "student@example.test"
