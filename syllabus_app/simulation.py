"""Persistent local fake. It never connects to Google or sends notifications."""

import json
from pathlib import Path
import sqlite3
from typing import Any

from syllabus_app.domain import new_id
from syllabus_app.sync import Conflict, ProviderError, RemoteEvent, Target


class SimulatedProvider:
    def __init__(self, path: Path, account: str = "demo-student") -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=5)
        self.db.execute("CREATE TABLE IF NOT EXISTS events (target TEXT, id TEXT, version TEXT, payload TEXT, PRIMARY KEY(target,id))")
        self.account = account

    def close(self) -> None:
        self.db.close()

    def calendars(self) -> list[Target]:
        return [Target("simulation", self.account, f"{self.account}.{suffix}", name, writable) for suffix, name, writable in (
            ("primary", "Simulated primary calendar", True),
            ("study", "Simulated study calendar", True),
            ("readonly", "Simulated read-only calendar", False),
        )]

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

    def get(self, target: Target, event_id: str) -> RemoteEvent | None:
        self._check(target)
        row = self.db.execute("SELECT version,payload FROM events WHERE target=? AND id=?", (target.key, event_id)).fetchone()
        return RemoteEvent(event_id, row[0], json.loads(row[1])) if row else None

    def app_events(self, target: Target) -> list[RemoteEvent]:
        self._check(target)
        return [RemoteEvent(row[0], row[1], json.loads(row[2])) for row in
                self.db.execute("SELECT id,version,payload FROM events WHERE target=?", (target.key,))]

    def create(self, target: Target, event_id: str, payload: dict[str, Any]) -> RemoteEvent:
        self._check(target, True)
        remote = RemoteEvent(event_id, new_id(), payload)
        try:
            with self.db:
                self.db.execute("INSERT INTO events VALUES (?, ?, ?, ?)", (target.key, event_id, remote.version, json.dumps(payload)))
        except sqlite3.IntegrityError as error:
            raise Conflict("The remote event already exists; reconcile before retrying") from error
        return remote

    def update(self, target: Target, event_id: str, payload: dict[str, Any], version: str) -> RemoteEvent:
        self._check(target, True)
        remote = RemoteEvent(event_id, new_id(), payload)
        with self.db:
            changed = self.db.execute("UPDATE events SET version=?,payload=? WHERE target=? AND id=? AND version=?", (remote.version, json.dumps(payload), target.key, event_id, version)).rowcount
            if not changed:
                raise Conflict("The remote event changed before update")
        return remote

    def delete(self, target: Target, event_id: str, version: str) -> None:
        self._check(target, True)
        with self.db:
            changed = self.db.execute("DELETE FROM events WHERE target=? AND id=? AND version=?", (target.key, event_id, version)).rowcount
            if not changed:
                raise Conflict("The remote event changed before deletion")
