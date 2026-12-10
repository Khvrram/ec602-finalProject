"""SQLite state, optimistic revisions, and atomic import/reconciliation boundaries."""

from contextlib import contextmanager
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
from typing import Any, Generator

from syllabus_app.domain import Course, MeetingProposal, Source, WorkItem, encode, revise


class StaleState(ValueError):
    """The saved state changed after a preview; read and review it again."""


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1, 2):
            self.db.close()
            raise ValueError(f"Database schema {version} is newer than this application supports")
        self.db.executescript("""
            BEGIN;
            CREATE TABLE IF NOT EXISTS courses (id TEXT PRIMARY KEY, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS sources (
                id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id),
                digest TEXT NOT NULL, version INTEGER NOT NULL, data TEXT NOT NULL,
                UNIQUE(course_id, digest), UNIQUE(course_id, version)
            );
            CREATE TABLE IF NOT EXISTS items (
                id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id),
                revision INTEGER NOT NULL CHECK(revision > 0), data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS candidates (
                id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id),
                data TEXT NOT NULL, decision TEXT NOT NULL DEFAULT 'pending',
                item_id TEXT REFERENCES items(id)
            );
            CREATE TABLE IF NOT EXISTS mappings (
                item_id TEXT NOT NULL REFERENCES items(id), target TEXT NOT NULL,
                data TEXT NOT NULL, PRIMARY KEY(item_id, target)
            );
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS meeting_proposals (
                source_id TEXT PRIMARY KEY REFERENCES sources(id), data TEXT NOT NULL,
                reviewed INTEGER NOT NULL DEFAULT 0
            );
            PRAGMA user_version = 2;
            COMMIT;
        """)

    def close(self) -> None:
        self.db.close()

    def courses(self) -> list[Course]:
        return [Course.from_data(json.loads(row[0])) for row in self.db.execute("SELECT data FROM courses ORDER BY rowid")]

    def course(self, course_id: str) -> Course:
        row = self.db.execute("SELECT data FROM courses WHERE id=?", (course_id,)).fetchone()
        if row is None:
            raise ValueError("Course not found")
        return Course.from_data(json.loads(row[0]))

    def add_course(self, course: Course) -> None:
        with self.db:
            self.db.execute("INSERT INTO courses VALUES (?, ?)", (course.id, encode(course)))

    def update_course(self, course: Course, previous: Course) -> None:
        """Changing presentation/defaults invalidates approval on every live item."""
        if course.id != previous.id:
            raise ValueError("Course identity cannot change")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.course(course.id) != previous:
                raise StaleState("Course changed; reopen it before saving")
            self.db.execute("UPDATE courses SET data=? WHERE id=?", (encode(course), course.id))
            for item in self.items(course.id):
                if item.review_status != "removed":
                    self._write_item(revise(item), item.revision)

    def items(self, course_id: str | None = None) -> list[WorkItem]:
        if course_id is None:
            rows = self.db.execute("SELECT data FROM items ORDER BY rowid")
        else:
            rows = self.db.execute("SELECT data FROM items WHERE course_id=? ORDER BY rowid", (course_id,))
        return [WorkItem.from_data(json.loads(row[0])) for row in rows]

    def item(self, item_id: str) -> WorkItem:
        row = self.db.execute("SELECT data FROM items WHERE id=?", (item_id,)).fetchone()
        if row is None:
            raise ValueError("Work item not found")
        return WorkItem.from_data(json.loads(row[0]))

    def _write_item(self, item: WorkItem, expected_revision: int | None) -> None:
        if expected_revision is None:
            if item.revision != 1:
                raise ValueError("New items start at revision 1")
            self.db.execute("INSERT INTO items VALUES (?, ?, ?, ?)", (item.id, item.course_id, item.revision, encode(item)))
        else:
            if item.revision != expected_revision + 1:
                raise ValueError("Save exactly one revision at a time")
            result = self.db.execute(
                "UPDATE items SET revision=?, data=? WHERE id=? AND course_id=? AND revision=?",
                (item.revision, encode(item), item.id, item.course_id, expected_revision),
            )
            if not result.rowcount:
                raise StaleState("Work changed; reopen it before saving")

    def save_item(self, item: WorkItem, expected_revision: int | None = None) -> None:
        with self.db:
            self._write_item(item, expected_revision)

    def save_manual_revision(self, item: WorkItem, previous: WorkItem, source: Source) -> None:
        """A correction and its provenance either both commit or neither commits."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if item.course_id != source.course_id or item.id != previous.id:
                raise ValueError("A correction must retain the course and item identity")
            self._insert_source(source)
            self._write_item(item, previous.revision)

    def _insert_source(self, source: Source) -> Source:
        """Called inside the caller's transaction so evidence and state stay atomic."""
        version = self.db.execute("SELECT COALESCE(MAX(version),0)+1 FROM sources WHERE course_id=?", (source.course_id,)).fetchone()[0]
        source = replace(source, version=version)
        self.db.execute("INSERT INTO sources VALUES (?, ?, ?, ?, ?)", (source.id, source.course_id, source.digest, version, encode(source)))
        return source

    def source(self, source_id: str) -> Source:
        row = self.db.execute("SELECT data FROM sources WHERE id=?", (source_id,)).fetchone()
        if row is None:
            raise ValueError("Source not found")
        return Source.from_data(json.loads(row[0]))

    def find_source(self, course_id: str, digest: str) -> Source | None:
        row = self.db.execute("SELECT id FROM sources WHERE course_id=? AND digest=?", (course_id, digest)).fetchone()
        return self.source(row[0]) if row else None

    def import_candidates(self, source: Source, items: tuple[WorkItem, ...], meetings: MeetingProposal | None = None) -> Source:
        """Source and inbox are one transaction, including duplicate detection."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            existing = self.find_source(source.course_id, source.digest)
            if existing:
                if meetings and existing.id == meetings.source_id:
                    self._insert_meetings(meetings)
                return existing
            source = self._insert_source(source)
            for item in items:
                if item.course_id != source.course_id or any(e.source_id != source.id for e in item.evidence):
                    raise ValueError("Candidate evidence must refer to its source and course")
                self.db.execute("INSERT INTO candidates(id,source_id,data) VALUES (?, ?, ?)", (item.id, source.id, encode(item)))
            if meetings:
                self._insert_meetings(meetings)
        return source

    def _insert_meetings(self, proposal: MeetingProposal) -> None:
        source = self.source(proposal.source_id)
        if source.course_id != proposal.course_id:
            raise ValueError("Meeting evidence must refer to its source and course")
        self.db.execute("INSERT OR IGNORE INTO meeting_proposals(source_id,data,reviewed) VALUES (?,?,?)",
                        (proposal.source_id, encode(proposal), int(not proposal.patterns and not proposal.dated)))

    def meeting_proposals(self, course_id: str) -> list[MeetingProposal]:
        rows = self.db.execute("SELECT m.data FROM meeting_proposals m JOIN sources s ON s.id=m.source_id WHERE s.course_id=? AND m.reviewed=0 ORDER BY s.version", (course_id,))
        return [MeetingProposal.from_data(json.loads(row[0])) for row in rows]

    def meeting_scan_complete(self, source_id: str) -> bool:
        return self.db.execute("SELECT 1 FROM meeting_proposals WHERE source_id=?", (source_id,)).fetchone() is not None

    def save_meetings(self, proposal: MeetingProposal, items: tuple[WorkItem, ...], expected_items: list[WorkItem], course: Course) -> None:
        """Save exactly the reviewed new sessions, or roll back the entire batch."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute("SELECT data,reviewed FROM meeting_proposals WHERE source_id=?", (proposal.source_id,)).fetchone()
            if row is None or row[1] or row[0] != encode(proposal):
                raise StaleState("Meeting proposal already reviewed or changed")
            if self.items(proposal.course_id) != expected_items or self.course(course.id) != course:
                raise StaleState("Course or work changed; preview meetings again")
            for item in items:
                if item.course_id != course.id or item.kind != "meeting" or item.review_status != "confirmed":
                    raise ValueError("Save only confirmed class sessions for this course")
                if any(old.kind == "meeting" and old.day == item.day for old in expected_items):
                    raise StaleState("A class session already exists on this date; review it instead")
                self._write_item(item, None)
            self.db.execute("UPDATE meeting_proposals SET reviewed=1 WHERE source_id=?", (proposal.source_id,))

    def candidates(self, course_id: str) -> list[WorkItem]:
        rows = self.db.execute(
            "SELECT c.data FROM candidates c JOIN sources s ON c.source_id=s.id WHERE s.course_id=? AND c.decision='pending' ORDER BY c.rowid",
            (course_id,),
        )
        return [WorkItem.from_data(json.loads(row[0])) for row in rows]

    def correct_candidate(self, previous: WorkItem, corrected: WorkItem, source: Source) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if (corrected.id != previous.id or corrected.course_id != previous.course_id
                    or source.course_id != previous.course_id or corrected.revision != 1
                    or corrected.review_status != "draft"):
                raise ValueError("A proposal correction must retain its identity and draft state")
            self._insert_source(source)
            changed = self.db.execute(
                "UPDATE candidates SET data=? WHERE id=? AND data=? AND decision='pending'",
                (encode(corrected), previous.id, encode(previous)),
            ).rowcount
            if not changed:
                raise StaleState("Proposal changed or was already reviewed")

    def decide_candidate(self, candidate: WorkItem, item: WorkItem | None, expected_revision: int | None = None, *, correction: Source | None = None) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute("SELECT data, decision FROM candidates WHERE id=?", (candidate.id,)).fetchone()
            if row is None or row[1] != "pending" or row[0] != encode(candidate):
                raise StaleState("Import proposal changed or was already reviewed")
            if item is not None:
                if item.course_id != candidate.course_id:
                    raise ValueError("Only merge work within the selected course")
                if correction:
                    if correction.course_id != item.course_id:
                        raise ValueError("Correction evidence must belong to the same course")
                    self._insert_source(correction)
                self._write_item(item, expected_revision)
            self.db.execute("UPDATE candidates SET decision=?, item_id=? WHERE id=?", ("accepted" if item else "discarded", item.id if item else None, candidate.id))

    def mapping(self, item_id: str, target: str) -> dict[str, Any] | None:
        row = self.db.execute("SELECT data FROM mappings WHERE item_id=? AND target=?", (item_id, target)).fetchone()
        return json.loads(row[0]) if row else None

    def mappings(self) -> list[tuple[str, str, dict[str, Any]]]:
        return [(row[0], row[1], json.loads(row[2])) for row in self.db.execute("SELECT item_id,target,data FROM mappings")]

    def save_mapping(self, item_id: str, target: str, value: dict[str, Any], expected: dict[str, Any] | None, revision: int | None = None) -> None:
        """Compare-and-swap prevents a stale preview/process replacing an operation."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.clear_job(target):
                raise StaleState("Finish or cancel the pending calendar clear before Sync")
            if self.mapping(item_id, target) != expected or (revision is not None and self.item(item_id).revision != revision):
                raise StaleState("Sync state changed; preview again")
            self.db.execute("INSERT INTO mappings VALUES (?, ?, ?) ON CONFLICT(item_id,target) DO UPDATE SET data=excluded.data", (item_id, target, json.dumps(value, sort_keys=True)))

    def clear_job(self, target: str) -> dict[str, Any] | None:
        return self.setting("calendar_clear:" + target)

    @contextmanager
    def clear_transaction(self, target: str, expected: dict[str, Any] | None) -> Generator[None, None, None]:
        """Serialize a clear/cancel step, including its bounded provider request."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.clear_job(target) != expected:
                raise StaleState("Calendar clear progress changed; reopen its preview")
            yield

    def save_clear_job(self, target: str, job: dict[str, Any], previous: dict[str, Any] | None) -> None:
        """Journal intent/results while holding clear_transaction."""
        if not self.db.in_transaction:
            raise RuntimeError("Calendar clear changes require a transaction")
        if self.clear_job(target) != previous:
            raise StaleState("Calendar clear progress changed; reopen its preview")
        if previous is None:
            selected = self.setting("target")
            if not selected or any(selected[k] != job["target"][k] for k in ("service", "account", "calendar_id")):
                raise StaleState("Calendar selection changed; preview the clear again")
            mappings = [m for _, key, m in self.mappings() if key == target]
            if any(m.get("pending") for m in mappings):
                raise StaleState("Resolve pending Sync operations before clearing the calendar")
            for entry in job["events"]:
                if entry["mapping"] is not None and (self.mapping(entry["item_id"], target) != entry["mapping"]
                        or self.item(entry["item_id"]).revision != entry["revision"]):
                    raise StaleState("Calendar mapping changed; preview the clear again")
        old = {e["remote"]["id"]: e for e in previous["events"]} if previous else {}
        for entry in job["events"]:
            before = old.get(entry["remote"]["id"], {})
            if entry["status"] != "deleted" or before.get("status") == "deleted" or entry["mapping"] is None:
                continue
            mapping = self.mapping(entry["item_id"], target)
            if mapping is None or mapping != entry["mapping"]:
                raise StaleState("Calendar mapping changed; retry to record the deletion")
            cleared = {**mapping, "pending": None, "deleted": True, "version": None,
                       "last_payload": None, "link": "", "cleared_revision": entry["revision"],
                       "outcome": "cleared through " + job["cutoff"]}
            self.db.execute("UPDATE mappings SET data=? WHERE item_id=? AND target=?",
                            (json.dumps(cleared, sort_keys=True), entry["item_id"], target))
        unfinished = any(e["status"] in {"pending", "retry"} for e in job["events"])
        self.db.execute("INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET data=excluded.data",
                        ("calendar_clear:" + target, json.dumps(job if unfinished else None)))

    def setting(self, key: str) -> Any:
        row = self.db.execute("SELECT data FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def set_setting(self, key: str, value: Any) -> None:
        with self.db:
            self.db.execute("INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET data=excluded.data", (key, json.dumps(value)))
