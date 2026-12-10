"""Persistent local fake. It never connects to Google or sends notifications.

It models the parts of Google Calendar that Sync depends on: event-ID rules,
reserved deleted IDs, cancelled stubs, ETag compare-and-swap, and the field
limits Google enforces, so tests catch bugs a lenient fake would hide.
"""

from collections.abc import Callable
from datetime import date, datetime
import json
from pathlib import Path
import re
import sqlite3
from typing import Any

from syllabus_app.domain import MAX_REMINDER_MINUTES, new_id, zone
from syllabus_app.sync import Conflict, NotFound, ProviderError, RemoteEvent, Target

# Google accepts lowercase a-v and 0-9, 5 to 1024 characters.
EVENT_ID = re.compile(r"[a-v0-9]{5,1024}")
CALENDAR_ZONE = "America/New_York"


def validate_event(payload: dict[str, Any]) -> None:
    """Reject what Google's insert/patch would reject; raises ProviderError with a precise reason."""

    def bad(reason: str) -> ProviderError:
        return ProviderError("Simulated Google rejected the event: " + reason)

    if len(str(payload.get("summary", ""))) > 1024:
        raise bad("summary is too long")
    if len(str(payload.get("description", ""))) > 8192:
        raise bad("description is too long")
    if "colorId" in payload and payload["colorId"] not in {str(n) for n in range(1, 12)}:
        raise bad("unknown colorId")
    private = payload.get("extendedProperties", {}).get("private", {})
    if private.get("app") != "syllabus-calendar" or not private.get("item"):
        raise bad("app-created events must carry their ownership markers")
    if sum(len(k) + len(str(v)) for k, v in private.items()) > 1024:
        raise bad("private properties are too large")
    start, end = payload.get("start", {}), payload.get("end", {})
    if ("date" in start) != ("date" in end) or ("dateTime" in start) != ("dateTime" in end):
        raise bad("start and end must both be all-day or both be timed")
    try:
        if "date" in start:
            if date.fromisoformat(end["date"]) <= date.fromisoformat(start["date"]):
                raise bad("an all-day event must end after it starts")
        else:
            first, last = datetime.fromisoformat(start["dateTime"]), datetime.fromisoformat(end["dateTime"])
            if first.tzinfo is None or last.tzinfo is None:
                raise bad("timed events need a UTC offset")
            if last <= first:
                raise bad("an event must end after it starts")
            for part in (start, end):
                if "timeZone" in part:
                    zone(part["timeZone"])
    except (KeyError, ValueError) as error:
        if isinstance(error, ProviderError):
            raise
        raise bad("invalid date, time or time zone") from None
    reminders = payload.get("reminders", {})
    overrides = reminders.get("overrides", [])
    if len(overrides) > 5:
        raise bad("at most five reminders are allowed")
    for override in overrides:
        if (
            override.get("method") not in {"popup", "email"}
            or not 0 <= override.get("minutes", -1) <= MAX_REMINDER_MINUTES
        ):
            raise bad("reminder method or minutes out of range")


class SimulatedProvider:
    def __init__(self, path: Path, account: str = "demo-student") -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=5)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS events (target TEXT, id TEXT, version TEXT, payload TEXT, PRIMARY KEY(target,id))"
        )
        self.db.execute("CREATE TABLE IF NOT EXISTS deleted_ids (target TEXT, id TEXT, PRIMARY KEY(target,id))")
        self.account = account
        # Tests set this to imitate a server that rewrites text (for example trimming whitespace).
        self.normalize: Callable[[dict[str, Any]], dict[str, Any]] | None = None

    def close(self) -> None:
        self.db.close()

    def calendars(self) -> list[Target]:
        return [
            Target("simulation", self.account, f"{self.account}.{suffix}", name, writable, CALENDAR_ZONE)
            for suffix, name, writable in (
                ("primary", "Simulated primary calendar", True),
                ("study", "Simulated study calendar", True),
                ("readonly", "Simulated read-only calendar", False),
            )
        ]

    def resolve(self, calendar_id: str) -> Target:
        if calendar_id == "primary":
            return self.calendars()[0]
        for target in self.calendars():
            if target.calendar_id == calendar_id:
                return target
        raise ProviderError("Calendar unavailable for the connected simulation account")

    def _check(self, target: Target, write: bool = False) -> None:
        current = self.resolve(target.calendar_id)
        if target.key != current.key or (write and not current.writable):
            raise ProviderError("Calendar identity or write permission changed")

    def _stored(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.normalize(json.loads(json.dumps(payload))) if self.normalize else payload

    def get(self, target: Target, event_id: str) -> RemoteEvent | None:
        """None for a deleted (cancelled) event; NotFound for an ID that never existed."""
        self._check(target)
        row = self.db.execute(
            "SELECT version,payload FROM events WHERE target=? AND id=?", (target.key, event_id)
        ).fetchone()
        if row:
            return RemoteEvent(event_id, row[0], json.loads(row[1]))
        if self.db.execute("SELECT 1 FROM deleted_ids WHERE target=? AND id=?", (target.key, event_id)).fetchone():
            return None
        raise NotFound("The simulated calendar has no such event")

    def app_events(self, target: Target) -> list[RemoteEvent]:
        self._check(target)
        return [
            RemoteEvent(row[0], row[1], json.loads(row[2]))
            for row in self.db.execute("SELECT id,version,payload FROM events WHERE target=?", (target.key,))
        ]

    def insert_foreign(self, target: Target, event_id: str, payload: dict[str, Any]) -> RemoteEvent:
        """Test helper: an event made by someone else, bypassing the app-event rules."""
        remote = RemoteEvent(event_id, new_id(), payload)
        with self.db:
            self.db.execute(
                "INSERT INTO events VALUES (?, ?, ?, ?)", (target.key, event_id, remote.version, json.dumps(payload))
            )
        return remote

    def external_edit(self, target: Target, event_id: str, payload: dict[str, Any]) -> RemoteEvent:
        """Test helper: someone edits the event in Google; app rules are not enforced and the ETag changes."""
        remote = RemoteEvent(event_id, new_id(), payload)
        with self.db:
            self.db.execute(
                "UPDATE events SET version=?,payload=? WHERE target=? AND id=?",
                (remote.version, json.dumps(payload), target.key, event_id),
            )
        return remote

    def create(self, target: Target, event_id: str, payload: dict[str, Any]) -> RemoteEvent:
        self._check(target, True)
        if not EVENT_ID.fullmatch(event_id):
            raise ProviderError("Simulated Google rejected the event: invalid event ID")
        validate_event(payload)
        stored = self._stored(payload)
        remote = RemoteEvent(event_id, new_id(), stored)
        try:
            with self.db:
                if self.db.execute(
                    "SELECT 1 FROM deleted_ids WHERE target=? AND id=?", (target.key, event_id)
                ).fetchone():
                    raise Conflict("That event ID was used by a deleted event and stays reserved")
                self.db.execute(
                    "INSERT INTO events VALUES (?, ?, ?, ?)", (target.key, event_id, remote.version, json.dumps(stored))
                )
        except sqlite3.IntegrityError as error:
            raise Conflict("The remote event already exists; reconcile before retrying") from error
        return remote

    def update(self, target: Target, event_id: str, payload: dict[str, Any], version: str) -> RemoteEvent:
        self._check(target, True)
        validate_event(payload)
        stored = self._stored(payload)
        remote = RemoteEvent(event_id, new_id(), stored)
        with self.db:
            changed = self.db.execute(
                "UPDATE events SET version=?,payload=? WHERE target=? AND id=? AND version=?",
                (remote.version, json.dumps(stored), target.key, event_id, version),
            ).rowcount
            if not changed:
                raise Conflict("The remote event changed before update")
        return remote

    def delete(self, target: Target, event_id: str, version: str) -> None:
        self._check(target, True)
        with self.db:
            changed = self.db.execute(
                "DELETE FROM events WHERE target=? AND id=? AND version=?", (target.key, event_id, version)
            ).rowcount
            if not changed:
                raise Conflict("The remote event changed before deletion")
            self.db.execute("INSERT OR IGNORE INTO deleted_ids VALUES (?, ?)", (target.key, event_id))
