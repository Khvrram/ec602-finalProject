"""An HTTP-level fake of the Google Calendar API behaviours Sync and Clear rely on.

It sits behind `requests`' session interface so the production `GoogleApi`
(retries, error mapping, redaction) and `GoogleProvider` run unmodified.
Behaviours verified against real Google: a deleted event is returned by GET as
200 with status "cancelled"; DELETE of a deleted event is 410; an ID that never
existed is 404; a stale If-Match gives 412 and leaves the event untouched;
deleted IDs stay reserved (409 on insert).
"""

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Callable, cast
from urllib.parse import unquote, urlparse

from google.auth.transport.requests import AuthorizedSession
from requests import Timeout

from syllabus_app.google import GoogleApi
from syllabus_app.sync import ProviderError


@dataclass
class Fault:
    """Make the nth (1-based) call of `method` answer with `status`.

    `applied` means the write took effect before the reply was lost or
    errored (the dangerous case); `timeout` raises a request timeout instead of a response.
    """

    method: str
    nth: int | None = None
    status: int = 500
    reason: str | None = None
    headers: dict[str, str] = field(default_factory=dict)
    applied: bool = False
    timeout: bool = False
    times: int = 1
    path_contains: str = ""
    seen: int = 0  # matching calls so far; `nth` counts only calls this fault could match


class Response:
    def __init__(self, status: int, body: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> None:
        self.status_code, self.body, self.headers = status, body if body is not None else {}, headers or {}

    def json(self) -> dict[str, Any]:
        return self.body


class CalendarServer:
    def __init__(self) -> None:
        self.account = "student@example.invalid"
        self.events: dict[str, dict[str, Any]] = {}
        self.calls: list[tuple[str, str, Any, Any, Any]] = []
        self.counter = 0
        self.lose: str | None = None
        self.deleted: set[str] = set()
        self.faults: list[Fault] = []
        self.sleeps: list[float] = []
        self.method_counts: Counter[str] = Counter()
        # Hook that imitates a server rewriting stored values (for example trimming description whitespace).
        self.normalize: Callable[[dict[str, Any]], None] | None = None
        self.calendar_list: list[dict[str, Any]] | None = None
        self.api = GoogleApi(cast(AuthorizedSession, self), sleep=self.sleeps.append, jitter=lambda: 0.0)

    # CalendarApi: lets `GoogleProvider(server)` run through the real GoogleApi.
    def call(self, method, path, *, params=None, body=None, etag=None):
        return self.api.call(method, path, params=params, body=body, etag=etag)

    # AuthorizedSession-shaped transport used by GoogleApi.
    def request(self, method, url, *, params=None, json=None, headers=None, **kwargs):
        path = urlparse(url).path.removeprefix("/calendar/v3")
        etag = (headers or {}).get("If-Match")
        self.calls.append((method, path, deepcopy(params), deepcopy(json), etag))
        self.method_counts[method] += 1
        fault = self._fault(method, path)
        if fault and not fault.applied:
            return self._fail(fault)
        response = self.handle(method, path, params or {}, json or {}, etag)
        if fault:
            return self._fail(fault)
        if method == self.lose:
            self.lose = None
            raise Timeout("lost reply")
        return response

    def _fault(self, method: str, path: str) -> Fault | None:
        for fault in self.faults:
            if fault.method != method or fault.path_contains not in path:
                continue
            fault.seen += 1
            if fault.times > 0 and (fault.nth is None or fault.nth == fault.seen):
                fault.times -= 1
                return fault
        return None

    @staticmethod
    def _fail(fault: Fault) -> Response:
        if fault.timeout:
            raise Timeout("lost reply")
        body = {
            "error": {
                "code": fault.status,
                "message": "SECRET-MESSAGE-CANARY",
                "errors": [{"reason": fault.reason}] if fault.reason else [],
            }
        }
        return Response(fault.status, body, fault.headers)

    def handle(self, method, path, params, body, etag) -> Response:
        if path == "/users/me/calendarList":
            if self.calendar_list is not None:
                return Response(200, {"items": deepcopy(self.calendar_list)})
            if not params.get("pageToken"):
                return Response(
                    200,
                    {
                        "items": [
                            {
                                "id": "shared@example.invalid",
                                "summary": "Shared",
                                "accessRole": "writer",
                                "timeZone": "America/Los_Angeles",
                            }
                        ],
                        "nextPageToken": "next",
                    },
                )
            return Response(
                200,
                {
                    "items": [
                        {
                            "id": self.account,
                            "primary": True,
                            "summary": "Primary",
                            "accessRole": "owner",
                            "timeZone": "America/New_York",
                        },
                        {"id": "readonly", "summary": "Read only", "accessRole": "reader", "timeZone": "UTC"},
                    ]
                },
            )
        if method == "GET" and path.endswith("/events"):
            assert params["privateExtendedProperty"] == "app=syllabus-calendar"
            assert params["singleEvents"] == "false" and params["showDeleted"] == "false"
            return Response(200, {"items": deepcopy(list(self.events.values()))})
        event_id = body["id"] if method == "POST" else unquote(path.rsplit("/", 1)[1])
        old = self.events.get(event_id)
        if method == "GET":
            if old:
                return Response(200, deepcopy(old))
            if event_id in self.deleted:  # verified live: a deleted event is a cancelled stub, not an error
                return Response(200, {"id": event_id, "status": "cancelled"})
            return Response(404, {"error": {"code": 404, "errors": [{"reason": "notFound"}]}})
        if method == "POST":
            if old or event_id in self.deleted:
                return Response(409, {"error": {"errors": [{"reason": "duplicate"}]}})
            result = deepcopy(body)
        else:
            if not old:
                return Response(
                    410 if event_id in self.deleted else 404, {"error": {"errors": [{"reason": "deleted"}]}}
                )
            if etag != old["etag"]:
                return Response(412, {"error": {"errors": [{"reason": "conditionNotMet"}]}})
            if method == "DELETE":
                del self.events[event_id]
                self.deleted.add(event_id)
                return Response(204)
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
                part["dateTime"] = (
                    datetime.fromisoformat(part["dateTime"]).astimezone(UTC).isoformat().replace("+00:00", "Z")
                )
            result[name] = part
        if not result["reminders"].get("overrides"):
            result["reminders"].pop("overrides", None)
        if self.normalize:
            self.normalize(result)
        self.counter += 1
        result.update(
            id=event_id,
            etag=str(self.counter),
            htmlLink=f"https://calendar.google.com/calendar/event?eid={event_id}",
            updated="2026-12-08T12:00:00Z",
        )
        self.events[event_id] = result
        return Response(200, deepcopy(result))

    def foreign(self, event_id: str, template: dict[str, Any], **changes: Any) -> dict[str, Any]:
        """Add an event made by someone else (copied from `template`, then changed)."""
        event = {**deepcopy(template), "id": event_id, **changes}
        self.counter += 1
        event["etag"] = str(self.counter)
        self.events[event_id] = event
        return event


__all__ = ["CalendarServer", "Fault", "Response", "ProviderError"]
