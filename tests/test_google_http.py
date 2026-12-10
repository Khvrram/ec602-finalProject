"""Exercise GoogleApi against a fake HTTP session: request shape and status mapping.

Other Google tests replace GoogleApi.call; these run the real call() so header,
timeout, redirect and error handling stay covered.
"""

from types import SimpleNamespace
from typing import Any, cast

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import AuthorizedSession
import pytest
import requests

from syllabus_app.google import BASE_URL, ApiError, GoogleApi, GoogleProvider
from syllabus_app.sync import Conflict, ProviderError


class FakeSession:
    """Returns queued responses or raises queued exceptions, recording every request."""

    def __init__(self, *outcomes: Any) -> None:
        self.outcomes = list(outcomes)
        self.requests: list[dict[str, Any]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> Any:
        self.requests.append({"method": method, "url": url, **kwargs})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def respond(status: int, body: Any = None, *, unreadable: bool = False) -> SimpleNamespace:
    def read() -> Any:
        if unreadable:
            raise ValueError("not JSON")
        return body

    return SimpleNamespace(status_code=status, json=read)


def api(*outcomes: Any) -> tuple[GoogleApi, FakeSession]:
    session = FakeSession(*outcomes)
    # No real sleeping: retryable statuses back off before the next attempt.
    return GoogleApi(cast(AuthorizedSession, session), sleep=lambda _: None, jitter=lambda: 0.0), session


def test_request_shape_for_a_conditional_write() -> None:
    client, session = api(respond(200, {"id": "e1"}))
    result = client.call(
        "PATCH", "/calendars/c/events/e1", params={"sendUpdates": "none"}, body={"summary": "x"}, etag='"v1"'
    )
    assert result == {"id": "e1"}
    sent = session.requests[0]
    assert sent["method"] == "PATCH" and sent["url"] == BASE_URL + "/calendars/c/events/e1"
    assert sent["headers"] == {"If-Match": '"v1"'}
    assert sent["json"] == {"summary": "x"} and sent["params"] == {"sendUpdates": "none"}
    assert sent["allow_redirects"] is False  # A redirect must never carry the bearer token elsewhere.
    connect, read = sent["timeout"]
    assert 0 < connect <= 30 and 0 < read <= 60


def test_reads_send_no_precondition_header() -> None:
    client, session = api(respond(200, {}))
    client.call("GET", "/users/me/calendarList")
    assert session.requests[0]["headers"] == {}


def test_empty_success_response_is_an_empty_result() -> None:
    client, _ = api(respond(204))
    assert client.call("DELETE", "/calendars/c/events/e1", etag='"v1"') == {}


@pytest.mark.parametrize("status", [409, 412])
def test_version_conflicts_are_reported_as_conflicts(status: int) -> None:
    client, _ = api(respond(status, {"error": {"message": "changed"}}))
    with pytest.raises(Conflict):
        client.call("PATCH", "/calendars/c/events/e1", etag='"old"')


@pytest.mark.parametrize("status", [301, 302, 400, 401, 403, 404, 410])
def test_other_statuses_raise_a_google_error_with_the_status(status: int) -> None:
    client, session = api(respond(status, {"error": {}}))
    with pytest.raises(ApiError) as caught:
        client.call("GET", "/users/me/calendarList")
    assert caught.value.status == status and f"HTTP {status}" in str(caught.value)
    assert not isinstance(caught.value, Conflict) and len(session.requests) == 1


@pytest.mark.parametrize("status", [429, 500, 502, 503])
def test_retryable_statuses_are_retried_then_raise_with_the_status(status: int) -> None:
    client, session = api(*(respond(status, {"error": {}}) for _ in range(4)))
    with pytest.raises(ApiError) as caught:
        client.call("GET", "/users/me/calendarList")
    assert caught.value.status == status and f"HTTP {status}" in str(caught.value)
    assert not isinstance(caught.value, Conflict) and len(session.requests) == 4


@pytest.mark.parametrize("status", [500, 502, 503])
def test_server_errors_on_writes_are_not_repeated_blindly(status: int) -> None:
    client, session = api(respond(status, {"error": {}}))
    with pytest.raises(ApiError):
        client.call("PATCH", "/calendars/c/events/e1", body={"summary": "x"}, etag='"v1"')
    assert len(session.requests) == 1  # a 5xx may have been applied; Sync reconciles instead


@pytest.mark.parametrize("body", [[], "text", None, 7])
def test_json_that_is_not_an_object_is_an_unreadable_response(body: Any) -> None:
    client, _ = api(respond(200, body))
    with pytest.raises(ProviderError, match="(?i)unreadable|unexpected|could not read") as caught:
        client.call("GET", "/users/me/calendarList")
    assert not isinstance(caught.value, ApiError)


def test_unparseable_json_is_an_unreadable_response() -> None:
    client, _ = api(respond(200, unreadable=True))
    with pytest.raises(ProviderError, match="(?i)unreadable|unexpected|could not read"):
        client.call("GET", "/users/me/calendarList")


@pytest.mark.parametrize(
    "failure",
    [
        requests.ConnectionError("down"),
        requests.Timeout("slow"),
        requests.exceptions.ChunkedEncodingError("cut"),
    ],
)
def test_network_failures_become_provider_errors_that_do_not_claim_success(failure: Exception) -> None:
    client, _ = api(failure)
    with pytest.raises(ProviderError) as caught:
        client.call("POST", "/calendars/c/events", body={})
    assert not isinstance(caught.value, (ApiError, Conflict))
    assert (
        "unknown" in str(caught.value) or "retry" in str(caught.value).lower()
    )  # A lost reply must not read as a clean failure.


def test_token_refresh_failure_asks_the_student_to_reconnect() -> None:
    client, _ = api(RefreshError("invalid_grant: Token has been expired or revoked."))
    with pytest.raises(ProviderError, match="(?i)reconnect|sign in") as caught:
        client.call("GET", "/users/me/calendarList")
    assert "invalid_grant" not in str(caught.value)  # Provider text must not leak token details.


def test_calendar_list_follows_pagination_tokens() -> None:
    def entry(identifier: str, primary: bool = False) -> dict[str, Any]:
        return {
            "id": identifier,
            "summary": identifier,
            "primary": primary,
            "accessRole": "owner",
            "timeZone": "America/New_York",
        }

    client, session = api(
        respond(200, {"items": [entry("other@example.invalid")], "nextPageToken": "next"}),
        respond(200, {"items": [entry("me@example.invalid", primary=True)]}),
    )
    targets = GoogleProvider(client).calendars()
    assert [target.calendar_id for target in targets] == ["other@example.invalid", "me@example.invalid"]
    assert "pageToken" not in session.requests[0]["params"]
    assert session.requests[1]["params"]["pageToken"] == "next"


def test_calendar_list_stops_on_a_repeated_page_token() -> None:
    page = {"items": [], "nextPageToken": "again"}
    client, _ = api(respond(200, page), respond(200, page), respond(200, page))
    with pytest.raises(ProviderError, match="repeated"):
        GoogleProvider(client).calendars()
