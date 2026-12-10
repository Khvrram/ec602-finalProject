"""Google Calendar I/O. Credentials, HTTP and provider boundaries are injectable."""

from copy import deepcopy
from dataclasses import dataclass
import logging
from pathlib import Path
import random
import time
from typing import Any, Callable, Protocol
from urllib.parse import quote, urlparse

from google.auth.exceptions import GoogleAuthError, RefreshError, TransportError
from google.auth.transport.requests import AuthorizedSession
from keyring.backend import KeyringBackend
from requests import RequestException

from syllabus_app import google_auth as auth
from syllabus_app import logs
from syllabus_app.domain import zone
from syllabus_app.sync import Conflict, NotFound, ProviderError, RemoteEvent, Target, Throttled

BASE_URL = "https://www.googleapis.com/calendar/v3"
FIELDS = ("summary", "description", "start", "end", "colorId", "reminders", "extendedProperties")
MARKERS = ("app", "item", "workspace")

# Only these Google `reason` codes are ever read from an error body, and never any message text.
THROTTLE_REASONS = frozenset(
    {"rateLimitExceeded", "userRateLimitExceeded", "quotaExceeded", "calendarUsageLimitsExceeded"}
)
REASON_ADVICE = {
    "accessNotConfigured": "The Google Calendar API is not enabled for this app's Google Cloud project. Enable it in "
    "the Cloud console, wait a minute, then retry.",
    "insufficientPermissions": "Both Calendar permissions were not approved. Use Connections to sign in again and "
    "approve both.",
    "forbiddenForNonOrganizer": "Google does not let you change this event because you are not its organizer.",
    "rateLimitExceeded": "Google is limiting requests. Wait a few minutes, then run Sync again.",
    "userRateLimitExceeded": "Google is limiting requests. Wait a few minutes, then run Sync again.",
    "quotaExceeded": "Google's request quota was reached. Wait a while, then run Sync again.",
    "calendarUsageLimitsExceeded": "Google's calendar usage limit was reached. Wait a while, then run Sync again.",
    "dailyLimitExceeded": "The daily Google Calendar request limit was reached. Try again tomorrow.",
    "notFound": "The calendar or event is unavailable. Check the selected account and calendar.",
    "forbidden": "Google refused this request. Check the selected calendar's permissions.",
}
STATUS_ADVICE = {
    400: "Check the reviewed dates and reminder settings.",
    401: "Reconnect through Connections; authorization expired or was revoked.",
    403: "Google refused the request. Check that the Calendar API is enabled, both permissions were approved and "
    "the calendar is writable.",
    404: "The calendar or event is unavailable. Check the selected account and calendar.",
    429: "Google rate-limited this request. Wait, then preview and retry Sync.",
}
MAX_RETRY_AFTER = 120.0
EVENTS_PAGE_SIZE = 2500  # Calendar API maximum for events.list


class ApiError(ProviderError):
    def __init__(self, status: int, reason: str | None = None) -> None:
        self.status, self.reason = status, reason
        advice = REASON_ADVICE.get(reason or "") or STATUS_ADVICE.get(
            status, "Check the service, then preview and retry the saved operation."
        )
        super().__init__(f"Google Calendar HTTP {status}. {advice}")


class ThrottledError(ApiError, Throttled):
    def __init__(self, status: int, reason: str | None = None, retry_after: float | None = None) -> None:
        super().__init__(status, reason)
        self.retry_after = retry_after


class NotFoundError(ApiError, NotFound):
    """HTTP 404 for an event ID: Google has never had it in this calendar."""


class NetworkError(ProviderError):
    reason = "network"


class ReconnectRequired(ProviderError):
    def __init__(self, message: str, reason: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason


class CalendarApi(Protocol):
    def call(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
        etag: str | None = None,
    ) -> dict[str, Any]: ...


def error_reason(response: Any) -> str | None:
    """The first whitelisted Google `reason` (or OAuth `error`) in an error body; nothing else is read."""
    try:
        document = response.json()
        error = document["error"] if isinstance(document, dict) else None
        if isinstance(error, dict):
            first = (error.get("errors") or [{}])[0]
            candidate = first.get("reason") if isinstance(first, dict) else None
        else:
            candidate = error
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None
    known = set(REASON_ADVICE) | auth.OAUTH_REASONS
    return candidate if isinstance(candidate, str) and candidate in known else None


def retry_after_seconds(response: Any) -> float | None:
    try:
        value = float(str(getattr(response, "headers", {}).get("Retry-After")))
    except (TypeError, ValueError, AttributeError):
        return None
    return min(max(value, 0.0), MAX_RETRY_AFTER)


class GoogleApi:
    def __init__(
        self,
        session: AuthorizedSession,
        *,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[], float] = random.random,
        attempts: int = 4,
    ) -> None:
        self.session, self.sleep, self.jitter, self.attempts = session, sleep, jitter, attempts

    def _send(
        self, method: str, path: str, params: dict[str, str] | None, body: dict[str, Any] | None, etag: str | None
    ) -> Any:
        try:
            return self.session.request(
                method,
                BASE_URL + path,
                params=params,
                json=body,
                headers={"If-Match": etag} if etag else {},
                timeout=(10, 30),
                allow_redirects=False,
            )
        except RefreshError as error:
            reason = auth.oauth_reason(error)
            if reason == "invalid_grant":
                failure = ReconnectRequired(
                    "Google no longer accepts the saved login. It was revoked, or an app in Google's Testing mode "
                    "expired it (about 7 days). Use Connections to sign in again.",
                    reason,
                )
            else:
                failure = ReconnectRequired(
                    "Saved Google access could not be refreshed. Use Connections to reconnect.", reason
                )
            raise self._logged(failure, method) from None
        except TransportError:
            raise self._logged(
                NetworkError(
                    "Network problem reaching Google. Check your connection and run Sync again; saved operations are "
                    "kept and reconciled safely."
                ),
                method,
            ) from None
        except GoogleAuthError:
            raise self._logged(
                ReconnectRequired("Saved Google access could not be refreshed. Use Connections to reconnect.", "auth"),
                method,
            ) from None
        except RequestException:
            raise self._logged(
                NetworkError(
                    "Network request failed; the result may be unknown. Run Sync again to reconcile the saved "
                    "operation safely."
                ),
                method,
            ) from None

    @staticmethod
    def _logged(error: ProviderError, method: str) -> ProviderError:
        logs.record("google_call_failed", error, level=logging.WARNING, method=method)
        return error

    def _retryable(self, method: str, status: int, reason: str | None) -> bool:
        if status == 429 or (status == 403 and reason in THROTTLE_REASONS):
            return True  # rejected before processing, safe for every method
        # A 5xx may have been applied; only idempotent reads are repeated blindly.
        return method == "GET" and status in (500, 502, 503, 504)

    def _delay(self, attempt: int, response: Any) -> float:
        waited = retry_after_seconds(response)
        if waited is not None:
            return waited + self.jitter()
        return min(32.0, 2.0**attempt) * (0.5 + self.jitter() / 2)

    def call(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
        etag: str | None = None,
    ) -> dict[str, Any]:
        for attempt in range(self.attempts):
            response = self._send(method, path, params, body, etag)
            status = response.status_code
            if 200 <= status < 300:
                break
            reason = error_reason(response)
            if status in (409, 412):
                raise self._logged(
                    Conflict(
                        "The remote event identity/version changed. Preview a retry or inspect "
                        "the remote conflict before overwriting."
                    ),
                    method,
                )
            retryable = self._retryable(method, status, reason)
            if retryable and attempt + 1 < self.attempts:
                logs.record("google_call_retry", http=status, reason=reason or "none", count=attempt + 1, method=method)
                self.sleep(self._delay(attempt, response))
                continue
            if status == 429 or (status == 403 and reason in THROTTLE_REASONS):
                raise self._logged(ThrottledError(status, reason, retry_after_seconds(response)), method)
            if status == 404 and "/events/" in path:
                raise self._logged(NotFoundError(status, reason), method)
            raise self._logged(ApiError(status, reason), method)
        if status == 204:
            return {}
        try:
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError
            return result
        except ValueError:
            raise self._logged(
                ProviderError("Google returned an unreadable response. Preview and retry the saved operation."), method
            ) from None


def event_path(target: Target, event_id: str | None = None) -> str:
    path = f"/calendars/{quote(target.calendar_id, safe='')}/events"
    return path + "/" + quote(event_id, safe="") if event_id else path


def remote_event(raw: dict[str, Any]) -> RemoteEvent:
    try:
        event_id, version = raw["id"], raw["etag"]
        if not isinstance(event_id, str) or not event_id or not isinstance(version, str) or not version:
            raise ValueError
        payload = {k: deepcopy(raw[k]) for k in FIELDS if k in raw}
        for key in ("start", "end"):
            if key in payload:
                payload[key] = {k: v for k, v in payload[key].items() if v is not None}
        private = raw.get("extendedProperties", {}).get("private", {})
        payload["extendedProperties"] = {"private": {k: private[k] for k in MARKERS if k in private}}
        reminders = payload.get("reminders", {})
        if not reminders.get("useDefault", True):
            reminders.setdefault("overrides", [])
        link = raw.get("htmlLink", "")
        parsed = urlparse(link)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in {"calendar.google.com", "www.google.com"}
            or parsed.path != "/calendar/event"
            or parsed.username
            or parsed.password
        ):
            link = ""
        modifiable = (
            not any(raw.get(k) for k in ("attendees", "attendeesOmitted", "recurrence", "recurringEventId", "locked"))
            and raw.get("eventType", "default") == "default"
        )
        return RemoteEvent(event_id, version, payload, link, modifiable)
    except (KeyError, TypeError, AttributeError, ValueError):
        raise ProviderError("Google returned an incomplete event. Retry or review its remote state.") from None


def calendar_target(account: str, entry: dict[str, Any]) -> Target:
    """One calendarList entry as a Target; raises KeyError/TypeError/ValueError if it is unusable."""
    return Target(
        "google",
        account,
        entry["id"],
        entry.get("summaryOverride", entry.get("summary", entry["id"])),
        entry.get("accessRole") in ("owner", "writer"),
        zone(entry["timeZone"]).key,
    )


class GoogleProvider:
    def __init__(self, api: CalendarApi) -> None:
        self.api = api

    def _entries(self) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        token, seen = "", set()
        while True:
            params = {"showHidden": "true", "maxResults": "250"}
            if token:
                params["pageToken"] = token
            result = self.api.call("GET", "/users/me/calendarList", params=params)
            page = result.get("items", [])
            if not isinstance(page, list) or not all(isinstance(c, dict) for c in page):
                raise ProviderError("Google returned an unreadable calendar list. Try Connections again.")
            entries.extend(c for c in page if not c.get("deleted"))
            token = result.get("nextPageToken", "")
            if not isinstance(token, str):
                raise ProviderError("Google returned an unreadable calendar page. Try Connections again.")
            if not token:
                return entries
            if token in seen:
                raise ProviderError("Google repeated a calendar page. Try Connections again.")
            seen.add(token)

    def _primary(self, entries: list[dict[str, Any]]) -> dict[str, Any]:
        primary = next((c for c in entries if c.get("primary")), None)
        if not primary or not primary.get("id") or primary["id"] == "primary":
            raise ProviderError("Could not resolve the Google account's primary calendar identity.")
        try:
            calendar_target(primary["id"], primary)
        except (KeyError, TypeError, ValueError):
            raise ProviderError(
                "Google returned incomplete details for the primary calendar. Refresh Connections."
            ) from None
        return primary

    def calendars(self) -> list[Target]:
        """Usable calendars. An entry with unusable details is skipped, never blocking the others."""
        entries = self._entries()
        account = self._primary(entries)["id"]
        targets = []
        for entry in entries:
            try:
                targets.append(calendar_target(account, entry))
            except (KeyError, TypeError, ValueError):
                logs.record("calendar_entry_skipped", reason="incomplete")
        return targets

    def resolve(self, calendar_id: str) -> Target:
        entries = self._entries()
        account = self._primary(entries)["id"]
        canonical = account if calendar_id == "primary" else calendar_id
        entry = next((c for c in entries if c.get("id") == canonical), None)
        if entry is None:
            raise ProviderError("Selected calendar is unavailable to this account. Choose a calendar in Connections.")
        try:
            return calendar_target(account, entry)
        except (KeyError, TypeError, ValueError):
            raise ProviderError(
                "Google returned incomplete details for the selected calendar. Refresh "
                "Connections or choose another calendar."
            ) from None

    def get(self, target: Target, event_id: str) -> RemoteEvent | None:
        """None for a deleted event (HTTP 410 or a cancelled stub); NotFound for HTTP 404, an ID Google never had."""
        try:
            result = self.api.call("GET", event_path(target, event_id), params={"eventLabelVersion": "0"})
        except ApiError as error:
            if error.status == 410:
                return None
            raise
        return None if result.get("status") == "cancelled" else remote_event(result)

    def app_events(self, target: Target) -> list[RemoteEvent]:
        """List marked events, including ones whose original workspace is gone."""
        events: dict[str, RemoteEvent] = {}
        token, seen = "", set()
        while True:
            params = {
                "privateExtendedProperty": "app=syllabus-calendar",
                "showDeleted": "false",
                "singleEvents": "false",
                "maxResults": str(EVENTS_PAGE_SIZE),
                "eventLabelVersion": "0",
            }
            if token:
                params["pageToken"] = token
            result = self.api.call("GET", event_path(target), params=params)
            page = result.get("items", [])
            if not isinstance(page, list) or not all(isinstance(e, dict) for e in page):
                raise ProviderError("Google returned an unreadable event list; no clear can be approved")
            for raw in page:
                if raw.get("status") != "cancelled":
                    event = remote_event(raw)
                    if event.id in events and events[event.id] != event:
                        raise Conflict("An event changed while listing; preview the clear again")
                    events[event.id] = event
            token = result.get("nextPageToken", "")
            if not isinstance(token, str) or token in seen:
                raise ProviderError("Google returned an invalid or repeated event page; preview again")
            if not token:
                return list(events.values())
            seen.add(token)

    def create(self, target: Target, event_id: str, payload: dict[str, Any]) -> RemoteEvent:
        # Always Private. Busy/Free comes from the reviewed payload (class sessions and exams: Busy).
        body = {
            **deepcopy(payload),
            "id": event_id,
            "visibility": "private",
            "transparency": payload.get("transparency", "transparent"),
        }
        return remote_event(
            self.api.call(
                "POST", event_path(target), body=body, params={"eventLabelVersion": "0", "sendUpdates": "none"}
            )
        )

    def update(self, target: Target, event_id: str, payload: dict[str, Any], version: str) -> RemoteEvent:
        # PATCH only controlled fields. Clear the old date shape explicitly when
        # switching all-day/timed; omission would retain Google's nested fields.
        body = deepcopy(payload)
        for key in ("start", "end"):
            value = body[key]
            if "date" in value:
                value.update(dateTime=None, timeZone=None)
            else:
                value["date"] = None
        return remote_event(
            self.api.call(
                "PATCH",
                event_path(target, event_id),
                body=body,
                etag=version,
                params={"eventLabelVersion": "0", "sendUpdates": "none"},
            )
        )

    def delete(self, target: Target, event_id: str, version: str) -> None:
        try:
            self.api.call("DELETE", event_path(target, event_id), etag=version, params={"sendUpdates": "none"})
        except ApiError as error:
            if error.status != 410:  # 410: already deleted, which is the state we wanted
                raise


@dataclass(frozen=True)
class DisconnectResult:
    removed: bool
    message: str


class GoogleConnection:
    """One desktop client/account at a time; no I/O until explicitly opened."""

    def __init__(self, client_path: Path, backend: KeyringBackend | None = None) -> None:
        self.client_path, self.backend = client_path, backend
        self.session: AuthorizedSession | None = None
        self.account: str | None = None  # keyring account name; remembered so Disconnect works without the JSON

    def open(self, login: bool = False, *, write: Callable[[str], None] = print) -> GoogleProvider:
        """Sign in (when asked) and open the saved login. A timeout raises SignInTimedOut so callers can offer a retry."""
        client = auth.load_client(self.client_path)
        self.account = client.keyring_name
        backend = self.backend if self.backend is not None else auth.native_keyring()
        if login:
            auth.authorize(client, backend, write=write)
        credentials = auth.stored_credentials(client, backend)
        self.close()
        self.session = AuthorizedSession(credentials)
        return GoogleProvider(GoogleApi(self.session))

    def disconnect(self, saved_account: str | None = None) -> DisconnectResult:
        """Remove the saved login. Works without the client JSON by using the account name saved at connect time."""
        backend = self.backend if self.backend is not None else auth.native_keyring()
        try:
            account = auth.load_client(self.client_path).keyring_name
        except auth.AuthError:
            account = saved_account
        self.close()
        if account is None:
            return DisconnectResult(
                False,
                (
                    "Nothing was removed: the credentials file is missing and this workspace has no record of which "
                    "Google login to remove. If you signed in before, a login named SyllabusCalendar.GoogleProof may "
                    "still be in your system credential store. Put the credentials JSON back and disconnect again, "
                    "or delete that entry yourself."
                ),
            )
        if auth.forget_account(account, backend):
            return DisconnectResult(
                True,
                "Disconnected. The saved Google login was removed from this computer. "
                "Previously sent events and reminders remain in Google. Reconnect to change them.",
            )
        return DisconnectResult(
            False,
            "No saved Google login was found for this client, so nothing was removed. "
            "Previously sent events and reminders remain in Google.",
        )

    def close(self) -> None:
        if self.session:
            self.session.close()
            self.session = None
