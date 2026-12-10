"""Exercise the production adapter through a realistic HTTP-shaped boundary."""

from copy import deepcopy
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import AuthorizedSession
import pytest
from requests import Timeout

from syllabus_app.application import add_manual
from syllabus_app.calendar_clear import execute_clear, preview_clear
from syllabus_app.domain import Course, confirm, revise
from syllabus_app.google import ApiError, GoogleApi, GoogleProvider, remote_event
from syllabus_app.store import Store
from syllabus_app.sync import Conflict, ProviderError, accept_remote_version, execute, preview, select_target, same_payload


class CalendarServer:
    def __init__(self) -> None:
        self.account = "student@example.invalid"
        self.events: dict[str, dict[str, Any]] = {}
        self.calls: list[tuple[str, str, Any, Any, Any]] = []
        self.counter = 0
        self.lose: str | None = None
        self.deleted: set[str] = set()

    def call(self, method, path, *, params=None, body=None, etag=None):
        self.calls.append((method, path, deepcopy(params), deepcopy(body), etag))
        params = params or {}
        body = body or {}
        if path == "/users/me/calendarList":
            if not params.get("pageToken"):
                return {"items": [{"id": "shared@example.invalid", "summary": "Shared", "accessRole": "writer", "timeZone": "America/Los_Angeles"}], "nextPageToken": "next"}
            return {"items": [{"id": self.account, "primary": True, "summary": "Primary", "accessRole": "owner", "timeZone": "America/New_York"},
                              {"id": "readonly", "summary": "Read only", "accessRole": "reader", "timeZone": "UTC"}]}
        if method == "GET" and path.endswith("/events"):
            assert params["privateExtendedProperty"] == "app=syllabus-calendar"
            assert params["singleEvents"] == "false" and params["showDeleted"] == "false"
            return {"items": deepcopy(list(self.events.values()))}
        event_id = body["id"] if method == "POST" else unquote(path.rsplit("/", 1)[1])
        old = self.events.get(event_id)
        if method == "GET":
            if not old:
                raise ApiError(404)
            return deepcopy(old)
        if method == "POST":
            if old or event_id in self.deleted:
                raise Conflict("ID is reserved")
            result = deepcopy(body)
        else:
            if not old:
                raise ApiError(410)
            if etag != old["etag"]:
                raise Conflict("Changed version")
            if method == "DELETE":
                del self.events[event_id]
                self.deleted.add(event_id)
                return {}
            result = deepcopy(old)
            for key, value in body.items():
                if isinstance(value, dict):
                    result.setdefault(key, {}).update(value)
                else:
                    result[key] = value
        for name in ("start", "end"):
            part = {k: v for k, v in result[name].items() if v is not None}
            assert not ("date" in part and "dateTime" in part), "PATCH must clear the previous date shape"
            if "dateTime" in part:
                part["dateTime"] = datetime.fromisoformat(part["dateTime"]).astimezone(UTC).isoformat().replace("+00:00", "Z")
            result[name] = part
        if not result["reminders"].get("overrides"):
            result["reminders"].pop("overrides", None)
        self.counter += 1
        result.update(id=event_id, etag=str(self.counter), htmlLink=f"https://calendar.google.com/calendar/event?eid={event_id}", updated="2026-12-08T12:00:00Z")
        self.events[event_id] = result
        if method == self.lose:
            self.lose = None
            raise ProviderError("Lost response")
        return deepcopy(result)


@pytest.fixture
def connected(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("CS101", "Fall", 2026, "America/New_York")
    store.add_course(course)
    server = CalendarServer()
    provider = GoogleProvider(server)
    target = select_target(store, provider, "primary")
    yield store, course, server, provider, target
    store.close()


def approved(store, course, **changes):
    draft = add_manual(store, course, "Report", "2026-12-09", "18:00")
    final = confirm(replace(draft, **changes), course)
    store.save_item(final, draft.revision)
    return final


def send(store, provider):
    return execute(store, provider, preview(store, provider))


def edit_confirm(store, course, item, **changes):
    draft = revise(item, **changes)
    store.save_item(draft, item.revision)
    final = confirm(draft, course)
    store.save_item(final, draft.revision)
    return final


def test_canonical_account_pagination_readonly_and_switch_guard(connected):
    store, course, server, provider, target = connected
    assert target.account == server.account == target.calendar_id
    assert len(provider.calendars()) == 3
    with pytest.raises(ProviderError, match="writable"):
        select_target(store, provider, "readonly")
    select_target(store, provider, "shared@example.invalid")
    server.account = "different@example.invalid"
    with pytest.raises(ProviderError, match="account changed"):
        preview(store, provider)
    assert all(call[0] == "GET" for call in server.calls)


def test_repeated_calendar_page_stops_without_writing(connected, monkeypatch):
    store, course, server, provider, target = connected
    calls = []
    def repeated_page(method, path, **kwargs):
        calls.append((method, path))
        return {"items": [], "nextPageToken": "same-page"}
    monkeypatch.setattr(server, "call", repeated_page)
    with pytest.raises(ProviderError, match="repeated a calendar page"):
        provider.calendars()
    assert calls == [("GET", "/users/me/calendarList")] * 2


def test_google_clear_checks_ownership_protection_and_conditional_delete(connected):
    store, course, server, provider, target = connected
    item = approved(store, course)
    send(store, provider)
    remote_id = store.mapping(item.id, target.key)["remote_id"]
    unrelated = deepcopy(server.events[remote_id])
    unrelated.update(id="unrelated", extendedProperties={})
    server.events["unrelated"] = unrelated
    protected = deepcopy(server.events[remote_id])
    protected.update(id="guests-added", attendees=[{"email": "guest@example.invalid"}])
    server.events["guests-added"] = protected
    plan = preview_clear(store, provider, date(2026, 12, 9))
    assert len(plan.job["events"]) == 1 and len(plan.warnings) == 1
    expected_version = server.events[remote_id]["etag"]
    assert execute_clear(store, provider, plan)[0].status == "deleted"
    assert set(server.events) == {"unrelated", "guests-added"}
    deletes = [c for c in server.calls if c[0] == "DELETE"]
    assert len(deletes) == 1 and deletes[0][4] == expected_version
    assert not preview(store, provider).operations


@pytest.mark.parametrize("change", [
    {"attendees": [{"email": "guest@example.invalid"}]},
    {"recurrence": ["RRULE:FREQ=DAILY"]},
    {"extendedProperties": {"private": {"app": "different-app"}}},
])
def test_clear_rechecks_protection_after_confirmation(connected, change):
    store, course, server, provider, target = connected
    approved(store, course)
    send(store, provider)
    plan = preview_clear(store, provider, date(2026, 12, 9))
    next(iter(server.events.values())).update(change)
    assert execute_clear(store, provider, plan)[0].status == "skipped"
    assert not any(call[0] == "DELETE" for call in server.calls)


@pytest.mark.parametrize("failure", [None, "repeat", "malformed", "changed"])
def test_app_event_listing_reads_empty_pages_and_rejects_unstable_results(connected, monkeypatch, failure):
    store, course, server, provider, target = connected
    approved(store, course)
    send(store, provider)
    raw = deepcopy(next(iter(server.events.values())))
    calls = []
    def paged(method, path, *, params=None, **kwargs):
        assert method == "GET" and path.endswith("/events")
        assert params is not None
        assert params["privateExtendedProperty"] == "app=syllabus-calendar"
        calls.append(params)
        if "pageToken" not in params:
            return {"items": [raw] if failure == "changed" else [], "nextPageToken": "second"}
        if failure == "repeat":
            return {"items": [], "nextPageToken": "second"}
        if failure == "malformed":
            return {"items": None}
        return {"items": [{**raw, "etag": "changed"}] if failure == "changed" else [raw]}
    monkeypatch.setattr(server, "call", paged)
    if failure:
        with pytest.raises(ProviderError):
            provider.app_events(target)
    else:
        assert [r.id for r in provider.app_events(target)] == [raw["id"]]
    assert len(calls) == 2


@pytest.mark.parametrize("method", ["POST", "PATCH"])
def test_normalized_lost_response_reconciles_after_restart_without_repeated_write(connected, tmp_path, method):
    store, course, server, provider, target = connected
    item = approved(store, course)
    if method == "PATCH":
        send(store, provider)
        edit_confirm(store, course, item, done=True, tags=("group",), important=True)
    server.lose = method
    assert send(store, provider)[0].status == "retry"
    pending = store.mapping(item.id, target.key)
    before = sum(c[0] == method for c in server.calls)
    reopened = Store(tmp_path / "work.sqlite3")
    try:
        result = send(reopened, provider)[0]
        assert result.status == "success" and result.link.startswith("https://calendar.google.com/")
        assert not preview(reopened, provider).operations
        saved = reopened.mapping(item.id, target.key)
        assert saved and pending and saved["remote_id"] == pending["remote_id"]
        assert sum(c[0] == method for c in server.calls) == before
        assert len(server.events) == 1
    finally:
        reopened.close()


def test_all_day_conversion_colors_reminders_and_conditional_patch_preserve_other_fields(connected):
    store, course, server, provider, target = connected
    item = approved(store, course)
    assert send(store, provider)[0].status == "success"
    mapping = store.mapping(item.id, target.key)
    remote = server.events[mapping["remote_id"]]
    remote["location"] = "Keep my location"
    final = edit_confirm(store, course, item, start=None, end=None, all_day=True, done=True)
    assert send(store, provider)[0].status == "success"
    updated = server.events[remote["id"]]
    assert updated["start"] == {"date": "2026-12-09"}
    assert updated["end"] == {"date": "2026-12-10"}
    assert updated["location"] == "Keep my location" and updated["colorId"] == course.color
    assert updated["reminders"] == {"useDefault": False} and "[Done]" in updated["summary"]
    assert updated["visibility"] == "private" and updated["transparency"] == "transparent"
    patch = next(c for c in server.calls if c[0] == "PATCH")
    assert patch[4] == mapping["version"] and patch[2]["eventLabelVersion"] == "0"
    assert not any(c[1].endswith("calendarList") and c[0] != "GET" for c in server.calls)
    edit_confirm(store, course, final, all_day=False, start="19:00", done=False, reminder_minutes=30)
    assert send(store, provider)[0].status == "success"
    assert server.events[remote["id"]]["reminders"]["overrides"] == [{"method": "popup", "minutes": 30}]


@pytest.mark.parametrize("extra", [{"attendees": [{"email": "guest@example.invalid"}]}, {"recurrence": ["RRULE:FREQ=DAILY"]}, {"locked": True}])
def test_external_meetings_cannot_be_overwritten_even_with_same_app_marker(connected, extra):
    store, course, server, provider, target = connected
    item = approved(store, course)
    send(store, provider)
    mapping = store.mapping(item.id, target.key)
    server.events[mapping["remote_id"]].update(extra)
    edit_confirm(store, course, item, important=True)
    assert send(store, provider)[0].status == "conflict"
    remote = provider.get(target, mapping["remote_id"])
    with pytest.raises(Conflict, match="owns"):
        accept_remote_version(store, provider, item.id, remote)
    assert not any(c[0] in ("PATCH", "DELETE") for c in server.calls)


def test_deleted_id_is_not_reused_but_recreation_stays_idempotent(connected):
    store, course, server, provider, target = connected
    item = approved(store, course)
    send(store, provider)
    old_id = store.mapping(item.id, target.key)["remote_id"]
    store.save_item(revise(item, review_status="removed"), item.revision)
    assert send(store, provider)[0].status == "success"
    removed = store.item(item.id)
    edit_confirm(store, course, removed)
    server.lose = "POST"
    assert send(store, provider)[0].status == "retry"
    new_id = store.mapping(item.id, target.key)["remote_id"]
    assert old_id != new_id and old_id in server.deleted
    assert send(store, provider)[0].status == "success" and len(server.events) == 1
    assert store.mapping(item.id, target.key)["remote_id"] == new_id


class Response:
    def __init__(self, status):
        self.status_code = status

    def json(self):
        return {"private": "never expose this response"}


class Session:
    def __init__(self, result):
        self.result = result
        self.kwargs = None

    def request(self, method, url, **kwargs):
        assert url.startswith("https://www.googleapis.com/calendar/v3/")
        self.kwargs = kwargs
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.mark.parametrize("status", [400, 401, 403, 404, 429, 500, 302, 409, 412])
def test_http_errors_redact_bodies_disable_redirects_and_bound_timeouts(status):
    session = Session(Response(status))
    api = GoogleApi(cast(AuthorizedSession, session))
    with pytest.raises(ProviderError) as caught:
        api.call("PATCH", "/calendars/synthetic/events/test", body={}, etag="v1")
    assert "never expose" not in str(caught.value)
    assert session.kwargs is not None
    assert session.kwargs["allow_redirects"] is False
    assert session.kwargs["headers"] == {"If-Match": "v1"}
    assert session.kwargs["timeout"] == (10, 30)
    assert isinstance(caught.value, Conflict) == (status in (409, 412))


@pytest.mark.parametrize("failure", [Timeout("private-token"), RefreshError("private-token")])
def test_network_and_expired_login_are_actionable_without_secret_leaks(failure):
    with pytest.raises(ProviderError) as caught:
        GoogleApi(cast(AuthorizedSession, Session(failure))).call("GET", "/users/me/calendarList")
    assert "private-token" not in str(caught.value)


def test_untrusted_event_links_are_not_displayed():
    raw = {"id": "id", "etag": "v", "htmlLink": "https://calendar.google.com@evil.invalid/token"}
    assert remote_event(raw).link == ""


@pytest.mark.parametrize("host", ["calendar.google.com", "www.google.com"])
def test_google_event_link_hosts_are_accepted(host):
    link = f"https://{host}/calendar/event?eid=synthetic"
    assert remote_event({"id": "id", "etag": "v", "htmlLink": link}).link == link


@pytest.mark.parametrize("bad", [{"items": None}, {"items": ["wrong"]}, {"items": [], "nextPageToken": {}}])
def test_malformed_calendar_response_is_recoverable(bad):
    class BrokenServer:
        def call(self, *args, **kwargs):
            return bad
    with pytest.raises(ProviderError, match="unreadable"):
        GoogleProvider(BrokenServer()).calendars()


def test_calendar_timezone_change_invalidates_an_approved_preview(connected):
    store, course, server, provider, target = connected
    approved(store, course, all_day=True, start=None)
    plan = preview(store, provider)
    class ChangedCalendar(GoogleProvider):
        def resolve(self, calendar_id):
            return replace(target, timezone="America/Los_Angeles")
    with pytest.raises(ValueError, match="Calendar selection changed"):
        execute(store, ChangedCalendar(server), plan)
    assert not server.events


def test_equivalent_timezone_aliases_do_not_cause_false_conflicts():
    assert same_payload({"start": {"dateTime": "2026-12-10T18:00:00-05:00", "timeZone": "US/Eastern"}},
                        {"start": {"dateTime": "2026-12-10T23:00:00Z", "timeZone": "America/New_York"}})
    assert not same_payload({"start": {"dateTime": "2026-12-10T18:00:00-05:00"}},
                            {"start": {"dateTime": "2026-12-10T18:00:00Z"}})


def test_one_invalid_target_reminder_does_not_block_other_approved_work(connected):
    store, course, server, provider, target = connected
    bad = approved(store, course, all_day=True, start=None, reminder_minutes=40320)
    good = approved(store, course)
    select_target(store, provider, "shared@example.invalid")
    plan = preview(store, provider)
    assert len(plan.warnings) == 1 and bad.title in plan.warnings[0]
    assert [op.item_id for op in plan.operations] == [good.id]
    assert execute(store, provider, plan)[0].status == "success"
    assert len(server.events) == 1


def test_pending_unperformed_all_day_write_requires_review_after_calendar_zone_change(connected):
    store, course, server, provider, target = connected
    item = approved(store, course, all_day=True, start=None)
    class InterruptedProvider(GoogleProvider):
        timezone = target.timezone
        interrupted = True
        def resolve(self, calendar_id):
            return replace(super().resolve(calendar_id), timezone=self.timezone)
        def create(self, target, event_id, payload):
            if self.interrupted:
                self.interrupted = False
                raise ProviderError("Interrupted before sending")
            return super().create(target, event_id, payload)
    interrupted = InterruptedProvider(server)
    assert send(store, interrupted)[0].status == "retry"
    interrupted.timezone = "America/Los_Angeles"
    assert send(store, interrupted)[0].status == "conflict"
    assert not server.events
    accept_remote_version(store, interrupted, item.id, None)
    assert send(store, interrupted)[0].status == "success"
    assert next(iter(server.events.values()))["reminders"]["overrides"][0]["minutes"] == 1080
