"""Google Calendar I/O. Credentials, HTTP and provider boundaries are injectable."""

from copy import deepcopy
from pathlib import Path
from typing import Any, Callable, Protocol
from urllib.parse import quote, urlparse

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from keyring.backend import KeyringBackend
from requests import RequestException

from syllabus_app import google_auth as auth
from syllabus_app.domain import zone
from syllabus_app.sync import Conflict, ProviderError, RemoteEvent, Target

BASE_URL = "https://www.googleapis.com/calendar/v3"
FIELDS = ("summary", "description", "start", "end", "colorId", "reminders", "extendedProperties")


class ApiError(ProviderError):
    def __init__(self, status: int) -> None:
        self.status = status
        advice = {
            400: "Check the reviewed dates and reminder settings.",
            401: "Reconnect through Connections; authorization expired or was revoked.",
            403: "Check Calendar API access, both permissions, and writable calendar access.",
            404: "The calendar or event is unavailable. Check the selected account and calendar.",
            429: "Google rate-limited this request. Wait, then preview and retry Sync.",
        }.get(status, "Check the service, then preview and retry the saved operation.")
        super().__init__(f"Google Calendar HTTP {status}. {advice}")


class CalendarApi(Protocol):
    def call(self, method: str, path: str, *, params: dict[str, str] | None = None,
             body: dict[str, Any] | None = None, etag: str | None = None) -> dict[str, Any]: ...


class GoogleApi:
    def __init__(self, session: AuthorizedSession) -> None:
        self.session = session

    def call(self, method: str, path: str, *, params: dict[str, str] | None = None,
             body: dict[str, Any] | None = None, etag: str | None = None) -> dict[str, Any]:
        try:
            response = self.session.request(method, BASE_URL + path, params=params, json=body,
                                            headers={"If-Match": etag} if etag else {},
                                            timeout=(10, 30), allow_redirects=False)
        except GoogleAuthError:
            raise ProviderError("Saved Google access could not be refreshed. Use Connections to reconnect.") from None
        except RequestException:
            raise ProviderError("Network request failed; the result may be unknown. Preview and retry Sync to reconcile the saved operation safely.") from None
        if response.status_code in (409, 412):
            raise Conflict("The remote event identity/version changed. Preview a retry or inspect the remote conflict before overwriting.")
        if not 200 <= response.status_code < 300:
            raise ApiError(response.status_code)
        if response.status_code == 204:
            return {}
        try:
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError
            return result
        except ValueError:
            raise ProviderError("Google returned an unreadable response. Preview and retry the saved operation.") from None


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
        payload["extendedProperties"] = {"private": {k: private[k] for k in ("app", "item") if k in private}}
        reminders = payload.get("reminders", {})
        if not reminders.get("useDefault", True):
            reminders.setdefault("overrides", [])
        link = raw.get("htmlLink", "")
        parsed = urlparse(link)
        if (parsed.scheme != "https" or parsed.hostname not in {"calendar.google.com", "www.google.com"}
                or parsed.path != "/calendar/event" or parsed.username or parsed.password):
            link = ""
        modifiable = not any(raw.get(k) for k in ("attendees", "attendeesOmitted", "recurrence", "recurringEventId", "locked")) and raw.get("eventType", "default") == "default"
        return RemoteEvent(event_id, version, payload, link, modifiable)
    except (KeyError, TypeError, AttributeError, ValueError):
        raise ProviderError("Google returned an incomplete event. Retry or review its remote state.") from None


class GoogleProvider:
    def __init__(self, api: CalendarApi) -> None:
        self.api = api

    def calendars(self) -> list[Target]:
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
            entries.extend(page)
            token = result.get("nextPageToken", "")
            if not isinstance(token, str):
                raise ProviderError("Google returned an unreadable calendar page. Try Connections again.")
            if not token:
                break
            if token in seen:
                raise ProviderError("Google repeated a calendar page. Try Connections again.")
            seen.add(token)
        primary = next((c for c in entries if c.get("primary")), None)
        if not primary or not primary.get("id") or primary["id"] == "primary":
            raise ProviderError("Could not resolve the Google account's primary calendar identity.")
        try:
            return [Target("google", primary["id"], c["id"], c.get("summaryOverride", c.get("summary", c["id"])),
                           c.get("accessRole") in ("owner", "writer"), zone(c["timeZone"]).key)
                    for c in entries if not c.get("deleted")]
        except (KeyError, TypeError, ValueError):
            raise ProviderError("Google returned incomplete calendar details. Refresh Connections.") from None

    def resolve(self, calendar_id: str) -> Target:
        targets = self.calendars()
        canonical = targets[0].account if calendar_id == "primary" else calendar_id
        target = next((t for t in targets if t.calendar_id == canonical), None)
        if target is None:
            raise ProviderError("Selected calendar is unavailable to this account. Choose a calendar in Connections.")
        return target

    def get(self, target: Target, event_id: str) -> RemoteEvent | None:
        try:
            result = self.api.call("GET", event_path(target, event_id), params={"eventLabelVersion": "0"})
        except ApiError as error:
            if error.status in (404, 410):
                return None
            raise
        return None if result.get("status") == "cancelled" else remote_event(result)

    def app_events(self, target: Target) -> list[RemoteEvent]:
        """List marked events, including ones whose original workspace is gone."""
        events: dict[str, RemoteEvent] = {}
        token, seen = "", set()
        while True:
            params = {"privateExtendedProperty": "app=syllabus-calendar", "showDeleted": "false",
                      "singleEvents": "false", "maxResults": "2500", "eventLabelVersion": "0"}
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
        body = {**deepcopy(payload), "id": event_id, "visibility": "private", "transparency": "transparent"}
        return remote_event(self.api.call("POST", event_path(target), body=body,
                                         params={"eventLabelVersion": "0", "sendUpdates": "none"}))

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
        return remote_event(self.api.call("PATCH", event_path(target, event_id), body=body, etag=version,
                                         params={"eventLabelVersion": "0", "sendUpdates": "none"}))

    def delete(self, target: Target, event_id: str, version: str) -> None:
        self.api.call("DELETE", event_path(target, event_id), etag=version, params={"sendUpdates": "none"})


class GoogleConnection:
    """One desktop client/account at a time; no I/O until explicitly opened."""
    def __init__(self, client_path: Path, backend: KeyringBackend | None = None) -> None:
        self.client_path, self.backend = client_path, backend
        self.session: AuthorizedSession | None = None

    def open(self, login: bool = False, *, write: Callable[[str], None] = print) -> GoogleProvider:
        client = auth.load_client(self.client_path)
        backend = self.backend if self.backend is not None else auth.native_keyring()
        if login:
            auth.authorize(client, backend, write=write)
        credentials = auth.stored_credentials(client, backend)
        self.close()
        self.session = AuthorizedSession(credentials)
        return GoogleProvider(GoogleApi(self.session))

    def disconnect(self) -> None:
        client = auth.load_client(self.client_path)
        auth.forget(client, self.backend if self.backend is not None else auth.native_keyring())
        self.close()

    def close(self) -> None:
        if self.session:
            self.session.close()
            self.session = None
