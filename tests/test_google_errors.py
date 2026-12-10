"""Distinct Google failures (#90), calendar-list robustness (#91) and event defaults (#121)."""

from typing import cast

from fake_google import CalendarServer, Fault
from google.auth.exceptions import RefreshError, TransportError
from google.auth.transport.requests import AuthorizedSession
import pytest
from requests import ConnectionError as RequestsConnectionError

from syllabus_app.application import add_manual
from syllabus_app.domain import Course, confirm
from syllabus_app.google import (
    ApiError,
    GoogleApi,
    GoogleProvider,
    NetworkError,
    NotFoundError,
    REASON_ADVICE,
    ReconnectRequired,
    ThrottledError,
)
from syllabus_app.store import Store
from syllabus_app.sync import NotFound, ProviderError, Throttled, execute, preview, select_target

CANARY = "SECRET-MESSAGE-CANARY"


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


def approved(store, course, title="Report", day="2026-12-09", start="18:00", **fields):
    draft = add_manual(store, course, title, day, start, **fields)
    item = confirm(draft, course)
    store.save_item(item, draft.revision)
    return item


def send(store, provider):
    return execute(store, provider, preview(store, provider))


class Session:
    """A transport that raises or answers on demand, for GoogleApi-level behaviour."""

    def __init__(self, *outcomes):
        self.outcomes, self.requests = list(outcomes), 0

    def request(self, method, url, **kwargs):
        self.requests += 1
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def api(server_or_session, sleeps=None):
    return GoogleApi(
        cast(AuthorizedSession, server_or_session),
        sleep=(sleeps if sleeps is not None else []).append,
        jitter=lambda: 0.0,
    )


# --- 404 vs 410 vs cancelled ----------------------------------------------------------------------


def test_get_distinguishes_deleted_cancelled_and_never_existed(connected) -> None:
    store, course, server, provider, target = connected
    item = approved(store, course)
    send(store, provider)
    event_id = store.mapping(item.id, target.key)["remote_id"]
    assert provider.get(target, event_id) is not None
    server.faults.append(Fault("GET", status=410, path_contains="/events/"))
    assert provider.get(target, event_id) is None  # HTTP 410: gone
    server.events.pop(event_id)
    server.deleted.add(event_id)
    assert provider.get(target, event_id) is None  # 200 with status "cancelled"
    with pytest.raises(NotFound) as caught:
        provider.get(target, "neverexisted00")  # HTTP 404
    assert isinstance(caught.value, NotFoundError) and caught.value.status == 404


def test_delete_treats_410_as_already_done_but_404_as_an_error(connected) -> None:
    store, course, server, provider, target = connected
    item = approved(store, course)
    send(store, provider)
    event_id = store.mapping(item.id, target.key)["remote_id"]
    version = server.events[event_id]["etag"]
    provider.delete(target, event_id, version)
    provider.delete(target, event_id, version)  # 410: the event is already gone
    with pytest.raises(NotFound):
        provider.delete(target, "neverexisted00", version)


def test_stale_etag_is_a_conflict_that_leaves_the_event(connected) -> None:
    store, course, server, provider, target = connected
    item = approved(store, course)
    send(store, provider)
    event_id = store.mapping(item.id, target.key)["remote_id"]
    from syllabus_app.sync import Conflict

    with pytest.raises(Conflict):
        provider.delete(target, event_id, "bogus")
    assert event_id in server.events


# --- network vs revoked login ---------------------------------------------------------------------


def test_offline_says_retry_and_keeps_the_pending_operation(connected) -> None:
    store, course, server, provider, target = connected
    item = approved(store, course)
    server.faults.append(Fault("POST", timeout=True))
    result = send(store, provider)[0]
    assert result.status == "retry" and "Network" in result.message and "reconnect" not in result.message.lower()
    assert store.mapping(item.id, target.key)["pending"]["kind"] == "create"
    assert send(store, provider)[0].status == "success" and len(server.events) == 1


@pytest.mark.parametrize(
    "failure,expected",
    [
        (TransportError("offline"), NetworkError),
        (RequestsConnectionError("offline"), NetworkError),
        (RefreshError("invalid_grant: Bad Request", {"error": "invalid_grant"}), ReconnectRequired),
        (RefreshError("other"), ReconnectRequired),
    ],
)
def test_refresh_failures_are_told_apart(failure, expected) -> None:
    with pytest.raises(ProviderError) as caught:
        api(Session(failure)).call("GET", "/users/me/calendarList")
    assert type(caught.value) is expected
    message = str(caught.value)
    if expected is NetworkError:
        assert "Network" in message and "sign in" not in message.lower()
    elif getattr(caught.value, "reason", None) == "invalid_grant":
        assert "7 days" in message and "sign in again" in message
    assert "offline" not in message and "Bad Request" not in message


# --- throttling and backoff -----------------------------------------------------------------------


def test_retry_after_is_honoured_and_a_throttled_get_succeeds_later() -> None:
    server = CalendarServer()
    server.faults.append(Fault("GET", status=429, headers={"Retry-After": "7"}, times=2, path_contains="/calendarList"))
    waits: list[float] = []
    result = api(server, waits).call("GET", "/users/me/calendarList")
    assert "items" in result and waits == [7.0, 7.0]


def test_exponential_backoff_with_jitter_is_bounded_and_stops() -> None:
    server = CalendarServer()
    server.faults.append(Fault("POST", status=429, times=99))
    waits: list[float] = []
    with pytest.raises(ThrottledError) as caught:
        api(server, waits).call("POST", "/calendars/c/events", body={"id": "abcde"})
    assert isinstance(caught.value, Throttled) and caught.value.status == 429
    assert (
        waits == [0.5, 1.0, 2.0] and len([c for c in server.calls if c[0] == "POST"]) == 4
    )  # base 1,2,4 halved by jitter 0


def test_rate_limit_403_is_throttling_but_other_403s_are_not_retried() -> None:
    server = CalendarServer()
    server.faults.append(Fault("POST", status=403, reason="userRateLimitExceeded", times=1))
    waits: list[float] = []
    api(server, waits).call(
        "POST",
        "/calendars/c/events",
        body={"id": "abcde", "start": {"date": "2026-12-09"}, "end": {"date": "2026-12-10"}, "reminders": {}},
    )
    assert len(waits) == 1
    server.faults.append(Fault("POST", status=403, reason="accessNotConfigured", times=9))
    waits.clear()
    with pytest.raises(ApiError) as caught:
        api(server, waits).call("POST", "/calendars/c/events", body={"id": "abcdf"})
    assert waits == [] and not isinstance(caught.value, Throttled)


def test_server_errors_retry_reads_but_never_blindly_repeat_writes() -> None:
    server = CalendarServer()
    server.faults.append(Fault("GET", status=503, times=2, path_contains="/calendarList"))
    waits: list[float] = []
    assert "items" in api(server, waits).call("GET", "/users/me/calendarList") and len(waits) == 2
    server.faults.append(Fault("POST", status=503, times=9))
    waits.clear()
    with pytest.raises(ApiError):
        api(server, waits).call("POST", "/calendars/c/events", body={"id": "abcde"})
    assert waits == [] and sum(1 for c in server.calls if c[0] == "POST") == 1  # a 5xx may have been applied


@pytest.mark.parametrize("reason", sorted(REASON_ADVICE))
def test_each_whitelisted_reason_has_its_own_message_and_no_body_text(reason) -> None:
    server = CalendarServer()
    server.faults.append(Fault("PATCH", status=403, reason=reason, times=99))
    with pytest.raises(ApiError) as caught:
        api(server).call("PATCH", "/calendars/c/events/abcde", body={}, etag="1")
    message = str(caught.value)
    assert message.endswith(REASON_ADVICE[reason]) and CANARY not in message
    assert caught.value.reason == reason


def test_unknown_reasons_fall_back_to_the_status_advice_and_never_echo_text() -> None:
    server = CalendarServer()
    server.faults.append(Fault("GET", status=403, reason=CANARY, times=9, path_contains="/calendarList"))
    with pytest.raises(ApiError) as caught:
        api(server).call("GET", "/users/me/calendarList")
    assert caught.value.reason is None and CANARY not in str(caught.value) and "Calendar API" in str(caught.value)


def test_throttled_batch_in_the_real_adapter_stops_and_converges_without_duplicates(connected) -> None:
    store, course, server, provider, target = connected
    for n in range(8):
        approved(store, course, f"Task {n}", day=f"2026-12-{10 + n}")
    server.faults.append(Fault("POST", status=429, headers={"Retry-After": "1"}, times=99))
    results = send(store, provider)
    assert all(r.status == "retry" for r in results)
    assert sum(1 for c in server.calls if c[0] == "POST") == 3 * 4  # three operations, four tries each, then stop
    assert "Not attempted" in results[-1].message and not server.events
    server.faults.clear()
    assert [r.status for r in send(store, provider)] == ["success"] * 8 and len(server.events) == 8


# --- one unusable calendar entry (#91) --------------------------------------------------------------

PRIMARY = {
    "id": "me@example.invalid",
    "primary": True,
    "summary": "Primary",
    "accessRole": "owner",
    "timeZone": "America/New_York",
}


def entries(*extra):
    server = CalendarServer()
    server.calendar_list = [PRIMARY, *extra]
    return server, GoogleProvider(server)


@pytest.mark.parametrize(
    "bad",
    [
        {"id": "odd@example.invalid", "summary": "Odd", "accessRole": "writer", "timeZone": "Not/AZone"},
        {"id": "nozone@example.invalid", "summary": "No zone", "accessRole": "reader"},
        {"id": "weird@example.invalid", "summary": "Weird", "accessRole": "owner", "timeZone": 5},
    ],
)
def test_one_malformed_entry_does_not_block_the_others(bad, tmp_path) -> None:
    server, provider = entries(
        bad, {"id": "ok@example.invalid", "summary": "Good", "accessRole": "writer", "timeZone": "UTC"}
    )
    assert [t.calendar_id for t in provider.calendars()] == ["me@example.invalid", "ok@example.invalid"]
    assert provider.resolve("ok@example.invalid").timezone == "UTC"
    assert provider.resolve("primary").calendar_id == "me@example.invalid"
    store = Store(tmp_path / "work.sqlite3")
    try:
        assert select_target(store, provider, "ok@example.invalid").name == "Good"
        preview(store, provider)  # Sync still works for the selected calendar
    finally:
        store.close()


def test_a_malformed_primary_or_selected_calendar_is_still_a_clear_error() -> None:
    bad = {"id": "odd@example.invalid", "summary": "Odd", "accessRole": "writer", "timeZone": "Not/AZone"}
    server, provider = entries(bad)
    with pytest.raises(ProviderError, match="selected calendar"):
        provider.resolve("odd@example.invalid")
    server.calendar_list = [{**PRIMARY, "timeZone": "Not/AZone"}]
    with pytest.raises(ProviderError, match="primary calendar"):
        provider.calendars()
    with pytest.raises(ProviderError, match="primary calendar"):
        provider.resolve("primary")


# --- Private and Busy/Free (#121) ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "kind,busy",
    [
        ("meeting", "opaque"),
        ("exam", "opaque"),
        ("assignment", "transparent"),
        ("group", "transparent"),
        ("other", "transparent"),
    ],
)
def test_requests_state_private_and_busy_for_classes_and_exams_free_for_deadlines(connected, kind, busy) -> None:
    store, course, server, provider, target = connected
    item = approved(store, course, title=f"A {kind}", kind=kind, end="19:00")
    send(store, provider)
    body = next(call[3] for call in server.calls if call[0] == "POST")
    assert body["visibility"] == "private" and body["transparency"] == busy
    stored = server.events[store.mapping(item.id, target.key)["remote_id"]]
    assert stored["visibility"] == "private" and stored["transparency"] == busy


def test_preview_discloses_visibility_and_availability(connected) -> None:
    store, course, server, provider, target = connected
    approved(store, course, title="Midterm", kind="exam")
    approved(store, course, title="Essay due", kind="assignment")
    from syllabus_app.terminal import Terminal

    output: list[str] = []
    Terminal(store, provider, read=lambda _: "", write=output.append).sync()
    text = "\n".join(output)
    assert "Visibility: Private; shown as Busy" in text and "Visibility: Private; shown as Free" in text


# --- Clear against the Google adapter: 404 is not "verified absent" (#90) -------------------------------------


def cutoff():
    from datetime import date

    return date(2026, 12, 9)


def test_clear_never_reports_verified_absent_after_a_single_404(connected) -> None:
    from syllabus_app.calendar_clear import execute_clear, preview_clear

    store, course, server, provider, target = connected
    item = approved(store, course)
    send(store, provider)
    server.faults.append(Fault("GET", nth=1, status=404, path_contains="/events/"))
    first = execute_clear(store, provider, preview_clear(store, provider, cutoff()))[0]
    assert first.status == "retry" and "HTTP 404" in first.message
    assert len(server.events) == 1 and not store.mapping(item.id, target.key)["deleted"]
    assert not any(c[0] == "DELETE" for c in server.calls)
    second = execute_clear(store, provider, preview_clear(store, provider, cutoff()))[0]
    assert second.status == "deleted" and not server.events and store.mapping(item.id, target.key)["deleted"]


def test_clear_requires_a_cancelled_or_410_answer_after_its_own_delete(connected) -> None:
    from syllabus_app.calendar_clear import execute_clear, preview_clear

    store, course, server, provider, target = connected
    item = approved(store, course)
    send(store, provider)
    # GETs: 1 = before the delete, 2 = the verification read. A 404 there proves nothing.
    server.faults.append(Fault("GET", nth=2, status=404, path_contains="/events/"))
    result = execute_clear(store, provider, preview_clear(store, provider, cutoff()))[0]
    assert result.status == "retry" and not server.events  # deleted in Google, but not yet verified
    assert not store.mapping(item.id, target.key)["deleted"]
    again = execute_clear(store, provider, preview_clear(store, provider, cutoff()))[0]
    assert again.status == "deleted" and "Already absent" in again.message  # the stub says cancelled
    assert sum(1 for c in server.calls if c[0] == "DELETE") == 1 and store.mapping(item.id, target.key)["deleted"]


def test_clear_treats_a_delete_that_raced_with_the_student_as_done(connected) -> None:
    from syllabus_app.calendar_clear import execute_clear, preview_clear

    store, course, server, provider, target = connected
    item = approved(store, course)
    send(store, provider)
    plan = preview_clear(store, provider, cutoff())
    event_id = store.mapping(item.id, target.key)["remote_id"]
    original = provider.delete

    def student_deletes_first(tgt, ident, version):
        server.events.pop(ident)
        server.deleted.add(ident)
        original(tgt, ident, version)  # answers 410, which the adapter accepts

    provider.delete = student_deletes_first
    result = execute_clear(store, provider, plan)[0]
    assert result.status == "deleted" and event_id in server.deleted


def test_sync_delete_in_google_adapter_recovers_from_a_404_blip(connected) -> None:
    from syllabus_app.domain import revise

    store, course, server, provider, target = connected
    item = approved(store, course)
    send(store, provider)
    store.save_item(revise(item, review_status="removed"), item.revision)
    server.faults.append(Fault("GET", nth=1, status=404, path_contains="/events/"))
    assert send(store, provider)[0].status == "retry" and len(server.events) == 1
    assert store.mapping(item.id, target.key)["deleted"] is False
    assert send(store, provider)[0].message == "Deleted in Google." and not server.events
