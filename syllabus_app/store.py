"""SQLite state, optimistic revisions, and atomic import/reconciliation boundaries."""

from contextlib import contextmanager
from dataclasses import dataclass, replace
import json
from pathlib import Path
import sqlite3
from typing import Any, Callable, Generator

from syllabus_app.domain import (
    Course,
    MeetingProposal,
    Source,
    WorkItem,
    approval_view,
    canonical_zone,
    clean_text,
    eligible,
    encode,
    revise,
)
from syllabus_app.legacy_zones import modern_zone


class StaleState(ValueError):
    """The saved state changed after a preview; read and review it again."""


class StoreBusy(ValueError, sqlite3.OperationalError):
    """Another window holds the database; nothing was changed. Try again."""


@dataclass(frozen=True)
class SourceRemoval:
    source: Source
    candidates: tuple[WorkItem, ...]
    meeting_state: tuple[str, int] | None
    remove: tuple[WorkItem, ...]
    keep: tuple[WorkItem, ...]


SCHEMA_VERSION = 5
MANUAL_VERSION_BASE = 1_000_000
TABLES = """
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
    CREATE TABLE IF NOT EXISTS removed_sources (
        source_id TEXT PRIMARY KEY REFERENCES sources(id), record TEXT
    );
"""
BUSY = "Another Syllabus Calendar window is saving or syncing. Wait a moment and try again."


@dataclass(frozen=True)
class CourseDeletion:
    course: Course
    items: tuple[WorkItem, ...]  # Live work that will be removed.
    synced: int  # How many of those have a Google event awaiting an approved deletion.
    candidates: tuple[WorkItem, ...]  # Suggestions that will be dismissed.
    syllabi: int


@dataclass(frozen=True)
class CourseEmptying:
    """Everything one course holds, so all of it can be removed in one step. The course itself stays."""

    course: Course
    sources: tuple[Source, ...]  # Active imported syllabi; each is recorded so Restore a removed syllabus works.
    items: tuple[WorkItem, ...]  # Every live item, including manual ones and ones shared between syllabi.
    candidates: tuple[WorkItem, ...]  # Pending suggestions that will be dismissed.
    schedules: tuple[tuple[str, int], ...]  # (source id, reviewed flag) for each class schedule in the course.

    @property
    def open_schedules(self) -> int:
        return sum(not reviewed for _, reviewed in self.schedules)

    @property
    def empty(self) -> bool:
        return not (self.sources or self.items or self.candidates or self.open_schedules)


@dataclass(frozen=True)
class CourseRestoration:
    course: Course
    items: tuple[WorkItem, ...]  # Work the deletion removed; returns as drafts.
    candidates: tuple[WorkItem, ...]  # Suggestions the deletion dismissed.
    schedules: int  # Class schedules the deletion marked reviewed that reopen.
    legacy: bool  # Deleted before deletions were recorded: only the course itself returns.


@dataclass(frozen=True)
class SourceRestoration:
    source: Source
    candidates: tuple[WorkItem, ...]  # Suggestions that return to the inbox.
    items: tuple[WorkItem, ...]  # Work removed with the syllabus that returns as drafts.
    reopen_schedule: bool
    legacy: bool  # Removed before removals were recorded: every dismissed suggestion returns.


class BusyAwareConnection(sqlite3.Connection):
    """Reports a database held by another window in words the student can act on."""

    def execute(self, *args: Any, **kwargs: Any) -> sqlite3.Cursor:
        try:
            return super().execute(*args, **kwargs)
        except sqlite3.OperationalError as error:
            if "locked" in str(error):
                raise StoreBusy(BUSY) from error
            raise

    def commit(self) -> None:
        try:
            super().commit()
        except sqlite3.OperationalError as error:
            if "locked" in str(error):
                raise StoreBusy(BUSY) from error
            raise


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=5, factory=BusyAwareConnection)
        self.db.row_factory = sqlite3.Row
        self.unreadable: dict[tuple[str, str], str] = {}
        self.upgrade_notes: list[str] = []  # What the schema upgrade changed that the student should know.
        try:
            self.db.execute("PRAGMA foreign_keys = ON")
            self._migrate(path)
        except sqlite3.OperationalError as error:
            self.db.close()
            if isinstance(error, StoreBusy):
                raise
            raise ValueError(f"Could not open the saved work: {error}") from error
        except BaseException:
            self.db.close()
            raise

    def _begin(self) -> None:
        self.db.execute("BEGIN IMMEDIATE")

    def _migrate(self, path: Path) -> None:
        """Bring an older database forward in one transaction, after copying it aside."""
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise ValueError(f"Database schema {version} is newer than this application supports")
        if version == SCHEMA_VERSION:
            return  # Nothing to write, so a second window is never locked out at startup.
        if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' LIMIT 1").fetchone():
            self.backup(path.with_name(f"{path.name}.v{version}.bak"))
        with self.db:
            self._begin()
            for statement in TABLES.split(";"):
                if statement.strip():
                    self.db.execute(statement)
            columns = {row[1] for row in self.db.execute("PRAGMA table_info(removed_sources)")}
            if "record" not in columns:  # v4: what a syllabus removal changed, so it can be undone.
                self.db.execute("ALTER TABLE removed_sources ADD COLUMN record TEXT")
            self.db.execute("CREATE INDEX IF NOT EXISTS items_by_course ON items(course_id)")
            self.db.execute("CREATE INDEX IF NOT EXISTS candidates_by_source ON candidates(source_id)")
            self.upgrade_notes = self._modernise_zones()  # v5: older zone spellings read as canonical IANA names.
            self._close_legacy_deletions()  # v5: courses deleted by flag only still have live work.
            self.db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def _modernise_zones(self) -> list[str]:
        """Rewrite older time-zone spellings (US/Eastern, EST, ...) in saved courses; returns warnings."""
        notes = []
        for course_id, data in self.db.execute("SELECT id, data FROM courses").fetchall():
            try:
                record = json.loads(data)
                modern = modern_zone(record["timezone"])
            except (ValueError, TypeError, KeyError, AttributeError):
                continue  # Unreadable for another reason; it stays and is reported when read.
            if modern is None:
                continue
            record["timezone"] = modern[0]
            self.db.execute(
                "UPDATE courses SET data=? WHERE id=?",
                (json.dumps(record, ensure_ascii=False, sort_keys=True), course_id),
            )
            if modern[1]:
                notes.append(f"{record.get('name', 'A course')}: {modern[1]}")
        return notes

    def _close_legacy_deletions(self) -> None:
        """A course hidden by its flag alone keeps live work whose events Sync would never delete."""
        for course in self.courses(include_deleted=True):
            if not course.deleted or self.setting(f"deleted_course:{course.id}"):
                continue
            items = tuple(i for i in self.items(course.id) if i.review_status != "removed")
            if items:
                self._record_course_deletion(course.id, items, tuple(self.candidates(course.id)))

    def backup(self, destination: Path) -> None:
        """Consistent copy of the whole database; an existing file is replaced."""
        destination.unlink(missing_ok=True)
        copy = sqlite3.connect(destination)
        try:
            self.db.backup(copy)
        finally:
            copy.close()

    def close(self) -> None:
        self.db.close()

    def _read[T](self, kind: str, identity: str, data: str, parse: Callable[[Any], T]) -> T | None:
        """Parse one saved record. A bad one is left in place, noted in `unreadable`, and skipped."""
        try:
            record = parse(json.loads(data))
        except (ValueError, TypeError, KeyError, AttributeError) as error:
            self.unreadable[(kind, identity)] = str(error)
            return None
        self.unreadable.pop((kind, identity), None)
        return record

    def unreadable_note(self) -> str | None:
        count = len(self.unreadable)
        if not count:
            return None
        return (
            f"{count} saved record{' was' if count == 1 else 's were'} skipped because "
            f"{'it' if count == 1 else 'they'} could not be read. Work saved in "
            f"{'it' if count == 1 else 'them'} is hidden and is not exported or synced; "
            "events already sent stay in Google (Connections > Clear app events can remove them)"
        )

    def courses(self, *, include_deleted: bool = False) -> list[Course]:
        rows = self.db.execute("SELECT id,data FROM courses ORDER BY rowid").fetchall()
        found = [course for row in rows if (course := self._read("course", row[0], row[1], Course.from_data))]
        return [c for c in found if include_deleted or not c.deleted]

    def course_or_none(self, course_id: str | None) -> Course | None:
        """The selectable course with this id; missing, unreadable and deleted courses give None."""
        row = self.db.execute("SELECT data FROM courses WHERE id=?", (course_id,)).fetchone() if course_id else None
        course = self._read("course", course_id or "", row[0], Course.from_data) if row else None
        return None if course is None or course.deleted else course

    def find_course(self, name: str, term: str, year: int, *, except_id: str = "") -> Course | None:
        """A live course with this name, term and year (compared without case or edge spaces)."""
        wanted = (clean_text(name, 100).casefold(), clean_text(term, 100).casefold(), year)
        return next(
            (
                c
                for c in self.courses()
                if c.id != except_id and (c.name.casefold(), c.term.casefold(), c.year) == wanted
            ),
            None,
        )

    def _reject_duplicate(self, course: Course) -> None:
        if self.find_course(course.name, course.term, course.year, except_id=course.id):
            raise ValueError(
                f"A course named {course.name} for {course.term} {course.year} already exists. "
                "Select it, or use a different name, term or year."
            )

    def course(self, course_id: str) -> Course:
        row = self.db.execute("SELECT data FROM courses WHERE id=?", (course_id,)).fetchone()
        if row is None:
            raise ValueError("Course not found")
        course = self._read("course", course_id, row[0], Course.from_data)
        if course is None:
            raise ValueError("This course could not be read; select another course")
        return course

    def repair_course_zone(self, course_id: str, name: str) -> Course:
        """Give a course whose saved time zone cannot be read a valid one; everything else is kept."""
        zone_name = canonical_zone(name).key
        with self.db:
            self._begin()
            row = self.db.execute("SELECT data FROM courses WHERE id=?", (course_id,)).fetchone()
            if row is None:
                raise ValueError("Course not found")
            record = json.loads(row[0])
            record["timezone"] = zone_name
            course = Course.from_data(record)  # Still raises if something besides the zone is wrong.
            self.db.execute("UPDATE courses SET data=? WHERE id=?", (encode(course), course_id))
        self.unreadable.pop(("course", course_id), None)
        return course

    def add_course(self, course: Course) -> None:
        with self.db:
            self._begin()
            self._reject_duplicate(course)
            self.db.execute("INSERT INTO courses VALUES (?, ?)", (course.id, encode(course)))

    def update_course(self, course: Course, previous: Course) -> int:
        """Save course settings; return how many confirmed items went back to review.

        Only a change to what the student approved (time zone, display length or
        reminder defaults that alter an item's timing or alarm) revokes approval.
        Names and colors change the next Sync's event without re-approval.
        """
        if course.id != previous.id:
            raise ValueError("Course identity cannot change")
        with self.db:
            self._begin()
            if self.course(course.id) != previous:
                raise StaleState("Course changed; reopen it before saving")
            if course == previous:
                return 0
            if (course.name, course.term, course.year) != (previous.name, previous.term, previous.year):
                self._reject_duplicate(course)  # Courses that already duplicate each other can still be edited.
            self.db.execute("UPDATE courses SET data=? WHERE id=?", (encode(course), course.id))
            demoted = 0
            for item in self.items(course.id):
                if eligible(item) and approval_view(item, previous) != approval_view(item, course):
                    self._write_item(revise(item), item.revision)
                    demoted += 1
            return demoted

    def items(self, course_id: str | None = None) -> list[WorkItem]:
        if course_id is None:
            rows = self.db.execute("SELECT id,data FROM items ORDER BY rowid").fetchall()
        else:
            rows = self.db.execute(
                "SELECT id,data FROM items WHERE course_id=? ORDER BY rowid", (course_id,)
            ).fetchall()
        return [item for row in rows if (item := self._read("item", row[0], row[1], WorkItem.from_data))]

    def item(self, item_id: str) -> WorkItem:
        row = self.db.execute("SELECT data FROM items WHERE id=?", (item_id,)).fetchone()
        if row is None:
            raise ValueError("Work item not found")
        item = self._read("item", item_id, row[0], WorkItem.from_data)
        if item is None:
            raise ValueError("This work item could not be read; it was left unchanged")
        return item

    def _write_item(self, item: WorkItem, expected_revision: int | None) -> None:
        if expected_revision is None:
            if item.revision != 1:
                raise ValueError("New items start at revision 1")
            self.db.execute(
                "INSERT INTO items VALUES (?, ?, ?, ?)", (item.id, item.course_id, item.revision, encode(item))
            )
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

    def save_items(self, changes: list[tuple[WorkItem, int]]) -> None:
        """Save reviewed revisions together; any stale item rolls the whole batch back."""
        with self.db:
            self._begin()
            for item, expected_revision in changes:
                self._write_item(item, expected_revision)

    def add_manual_item(self, item: WorkItem, source: Source) -> None:
        """A manual entry's provenance, accepted proposal row and item commit together or not at all."""
        if item.course_id != source.course_id or any(e.source_id != source.id for e in item.evidence):
            raise ValueError("Manual evidence must refer to its source and course")
        with self.db:
            self._begin()
            source = self._insert_source(source)
            self._write_item(item, None)
            self.db.execute(
                "INSERT INTO candidates(id,source_id,data,decision,item_id) VALUES (?, ?, ?, 'accepted', ?)",
                (item.id, source.id, encode(item), item.id),
            )

    def save_manual_revision(self, item: WorkItem, previous: WorkItem, source: Source) -> None:
        """A correction and its provenance either both commit or neither commits."""
        with self.db:
            self._begin()
            if item.course_id != source.course_id or item.id != previous.id:
                raise ValueError("A correction must retain the course and item identity")
            self._insert_source(source)
            self._write_item(item, previous.revision)

    def _insert_source(self, source: Source) -> Source:
        """Called inside the caller's transaction so evidence and state stay atomic."""
        # Imported files count 1, 2, 3...; manual entries and corrections use a separate range so they never
        # consume the numbers students see ("syllabus.pdf - version 2").
        low, high = (1, MANUAL_VERSION_BASE) if source.page_ocr else (MANUAL_VERSION_BASE, 1 << 62)
        version = self.db.execute(
            "SELECT COALESCE(MAX(version),?)+1 FROM sources WHERE course_id=? AND version>=? AND version<?",
            (low - 1, source.course_id, low, high),
        ).fetchone()[0]
        source = replace(source, version=version)
        self.db.execute(
            "INSERT INTO sources VALUES (?, ?, ?, ?, ?)",
            (source.id, source.course_id, source.digest, version, encode(source)),
        )
        return source

    def source(self, source_id: str) -> Source:
        row = self.db.execute("SELECT data FROM sources WHERE id=?", (source_id,)).fetchone()
        if row is None:
            raise ValueError("Source not found")
        return Source.from_data(json.loads(row[0]))

    def source_names(self, item: WorkItem) -> dict[str, str]:
        """File names behind an item's evidence, for readable event descriptions."""
        names = {}
        for source_id in dict.fromkeys(e.source_id for e in item.evidence):
            row = self.db.execute("SELECT data FROM sources WHERE id=?", (source_id,)).fetchone()
            if row:
                names[source_id] = Source.from_data(json.loads(row[0])).name
        return names

    def find_source(self, course_id: str, digest: str) -> Source | None:
        row = self.db.execute("SELECT id FROM sources WHERE course_id=? AND digest=?", (course_id, digest)).fetchone()
        return self.source(row[0]) if row else None

    def imported_sources(self, course_id: str) -> list[Source]:
        rows = self.db.execute("SELECT data FROM sources WHERE course_id=? ORDER BY version", (course_id,))
        return [
            source
            for row in rows
            if (source := Source.from_data(json.loads(row[0]))).page_ocr and not self.source_removed(source.id)
        ]

    def source_removed(self, source_id: str) -> bool:
        return self.db.execute("SELECT 1 FROM removed_sources WHERE source_id=?", (source_id,)).fetchone() is not None

    def require_active_source(self, source_id: str) -> None:
        if self.source_removed(source_id):
            raise StaleState(
                "This syllabus was removed from this course. Its suggestions stay dismissed. To bring it back use Courses > More course actions > Restore a removed syllabus, or import into the correct course."
            )

    @staticmethod
    def original_sources(item: WorkItem) -> set[str]:
        # Corrections have no page. The first evidence also covers manual entries.
        return {e.source_id for index, e in enumerate(item.evidence) if index == 0 or e.page is not None}

    def blocks_meeting(self, item: WorkItem) -> bool:
        roots = self.original_sources(item)
        return item.review_status != "removed" or not roots or any(not self.source_removed(s) for s in roots)

    def meeting_conflicts(
        self, item: WorkItem, existing: list[WorkItem], *, overlap_only: bool = True
    ) -> list[WorkItem]:
        """Live classes the proposed one collides with: overlapping times, or any class that day."""

        def overlaps(old: WorkItem) -> bool:
            if not (old.start and old.end and item.start and item.end):
                return True
            return old.start < item.end and item.start < old.end

        return [
            old
            for old in existing
            if old.id != item.id
            and old.kind == "meeting"
            and old.day == item.day
            and self.blocks_meeting(old)
            and (not overlap_only or overlaps(old))
        ]

    def preview_source_removal(self, source_id: str) -> SourceRemoval:
        self.require_active_source(source_id)
        source = self.source(source_id)
        if not source.page_ocr:
            raise ValueError("Choose an imported syllabus or announcement")
        candidates = tuple(
            item for item in self.candidates(source.course_id) if any(e.source_id == source.id for e in item.evidence)
        )
        row = self.db.execute("SELECT data,reviewed FROM meeting_proposals WHERE source_id=?", (source_id,)).fetchone()
        remove, keep = [], []
        for item in self.items(source.course_id):
            if item.review_status == "removed" or not any(e.source_id == source_id for e in item.evidence):
                continue
            other_sources = self.original_sources(item) - {source_id}
            shared = any(not self.source_removed(s) for s in other_sources)
            (keep if shared else remove).append(item)
        return SourceRemoval(source, candidates, (row[0], row[1]) if row else None, tuple(remove), tuple(keep))

    def remove_source(self, plan: SourceRemoval) -> None:
        """Dismiss one import atomically; keep identities/mappings for approved Sync."""
        with self.db:
            self._begin()
            if self.preview_source_removal(plan.source.id) != plan:
                raise StaleState("Syllabus or work changed; preview removal again")
            record = {
                "dismissed": [c.id for c in plan.candidates],
                "meeting_reviewed": int(plan.meeting_state[1]) if plan.meeting_state else None,
                "removed": [[i.id, i.revision + 1] for i in plan.remove],
            }
            self.db.execute("INSERT INTO removed_sources VALUES (?, ?)", (plan.source.id, json.dumps(record)))
            self.db.execute(
                "UPDATE candidates SET decision='discarded' WHERE source_id=? AND decision='pending'", (plan.source.id,)
            )
            self.db.execute("UPDATE meeting_proposals SET reviewed=1 WHERE source_id=?", (plan.source.id,))
            for item in plan.remove:
                self._write_item(revise(item, review_status="removed"), item.revision)
            for item in plan.keep:
                self._write_item(revise(item), item.revision)

    def preview_course_deletion(self, course_id: str) -> CourseDeletion:
        course = self.course(course_id)
        if course.deleted:
            raise ValueError("This course is already deleted")
        live = tuple(i for i in self.items(course_id) if i.review_status != "removed")
        synced = sum(1 for i in live if any(m for t, m in self._mappings_of(i.id) if not m.get("deleted")))
        return CourseDeletion(
            course, live, synced, tuple(self.candidates(course_id)), len(self.imported_sources(course_id))
        )

    def preview_course_emptying(self, course_id: str) -> CourseEmptying:
        """Exactly what removing everything from a course will change; reads only."""
        course = self.course(course_id)
        if course.deleted:
            raise ValueError("This course is deleted; restore it first")
        live = tuple(i for i in self.items(course_id) if i.review_status != "removed")
        rows = self.db.execute(
            "SELECT m.source_id, m.reviewed FROM meeting_proposals m JOIN sources s ON s.id=m.source_id "
            "WHERE s.course_id=? AND NOT EXISTS (SELECT 1 FROM removed_sources r WHERE r.source_id=s.id) "
            "ORDER BY s.version",
            (course_id,),
        )
        schedules = tuple((row[0], int(row[1])) for row in rows)
        return CourseEmptying(
            course, tuple(self.imported_sources(course_id)), live, tuple(self.candidates(course_id)), schedules
        )

    def empty_course(self, plan: CourseEmptying) -> None:
        """Remove every syllabus, item, suggestion and open class schedule of a course in one transaction.

        Each syllabus is recorded the way `remove_source` records it, so it can be restored on its own. Items are
        removed even when shared between syllabi or added by hand; mappings stay so Sync can propose the deletions."""
        with self.db:
            self._begin()
            try:
                current = self.preview_course_emptying(plan.course.id)
            except ValueError as error:
                raise StaleState("The course was deleted; nothing was removed") from error
            if current != plan:
                raise StaleState("The course or its work changed; preview removing everything again")
            reviewed = dict(plan.schedules)
            for source in plan.sources:
                record = {
                    "dismissed": [c.id for c in plan.candidates if any(e.source_id == source.id for e in c.evidence)],
                    "meeting_reviewed": reviewed.get(source.id),
                    "removed": [
                        [i.id, i.revision + 1] for i in plan.items if any(e.source_id == source.id for e in i.evidence)
                    ],
                }
                self.db.execute("INSERT INTO removed_sources VALUES (?, ?)", (source.id, json.dumps(record)))
            for candidate in plan.candidates:
                self.db.execute(
                    "UPDATE candidates SET decision='discarded' WHERE id=? AND decision='pending'", (candidate.id,)
                )
            for source_id, _ in plan.schedules:
                self.db.execute("UPDATE meeting_proposals SET reviewed=1 WHERE source_id=?", (source_id,))
            for item in plan.items:
                self._write_item(revise(item, review_status="removed"), item.revision)

    def _mappings_of(self, item_id: str) -> list[tuple[str, dict[str, Any]]]:
        return [(t, m) for i, t, m in self.mappings() if i == item_id]

    def delete_course(self, plan: CourseDeletion) -> None:
        """Hide a course and remove its work locally. Mappings stay so Sync can propose event deletion."""
        with self.db:
            self._begin()
            try:
                current = self.preview_course_deletion(plan.course.id)
            except ValueError as error:
                raise StaleState("The course was already deleted; preview again") from error
            if current != plan:
                raise StaleState("The course or its work changed; preview the deletion again")
            self._record_course_deletion(plan.course.id, plan.items, plan.candidates)
            self.db.execute(
                "UPDATE courses SET data=? WHERE id=?", (encode(replace(plan.course, deleted=True)), plan.course.id)
            )
            if self.setting("course") == plan.course.id:
                self.db.execute(
                    "INSERT INTO settings VALUES ('course', 'null') ON CONFLICT(key) DO UPDATE SET data='null'"
                )

    def _record_course_deletion(
        self, course_id: str, items: tuple[WorkItem, ...], candidates: tuple[WorkItem, ...]
    ) -> None:
        """Remove a deleted course's work locally and record what changed so Restore can undo it."""
        open_schedules = [
            row[0]
            for row in self.db.execute(
                "SELECT source_id FROM meeting_proposals WHERE reviewed=0 AND source_id IN "
                "(SELECT id FROM sources WHERE course_id=?)",
                (course_id,),
            )
        ]
        record = {
            "items": [[i.id, i.revision + 1] for i in items],
            "dismissed": [c.id for c in candidates],
            "schedules": open_schedules,
        }
        self.db.execute(
            "INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET data=excluded.data",
            (f"deleted_course:{course_id}", json.dumps(record)),
        )
        for item in items:
            self._write_item(revise(item, review_status="removed"), item.revision)
        self.db.execute(
            "UPDATE candidates SET decision='discarded' WHERE decision='pending' AND source_id IN "
            "(SELECT id FROM sources WHERE course_id=?)",
            (course_id,),
        )
        self.db.execute(
            "UPDATE meeting_proposals SET reviewed=1 WHERE source_id IN (SELECT id FROM sources WHERE course_id=?)",
            (course_id,),
        )

    def deleted_courses(self) -> list[Course]:
        return [c for c in self.courses(include_deleted=True) if c.deleted]

    def preview_course_restore(self, course_id: str) -> CourseRestoration:
        """Exactly what undoing a course deletion will change; reads only."""
        course = self.course(course_id)
        if not course.deleted:
            raise ValueError("This course is not deleted")
        if self.find_course(course.name, course.term, course.year, except_id=course.id):
            raise ValueError(
                f"A course named {course.name} for {course.term} {course.year} already exists. "
                "Rename that course before restoring this one."
            )
        record = self.setting(f"deleted_course:{course_id}")
        items, candidates = [], []
        if record:
            for item_id, revision in record["items"]:
                saved = self.db.execute("SELECT data FROM items WHERE id=?", (item_id,)).fetchone()
                item = self._read("item", item_id, saved[0], WorkItem.from_data) if saved else None
                if item and item.review_status == "removed" and item.revision == revision:
                    items.append(item)
            for candidate_id in record["dismissed"]:
                row = self.db.execute(
                    "SELECT data FROM candidates WHERE id=? AND decision='discarded'", (candidate_id,)
                ).fetchone()
                if row and (candidate := self._read("proposal", candidate_id, row[0], WorkItem.from_data)):
                    candidates.append(candidate)
        schedules = len(record["schedules"]) if record else 0
        return CourseRestoration(course, tuple(items), tuple(candidates), schedules, record is None)

    def restore_course(self, plan: CourseRestoration) -> None:
        """Undo a course deletion atomically; work removed on purpose before it stays removed."""
        with self.db:
            self._begin()
            try:
                current = self.preview_course_restore(plan.course.id)
            except ValueError as error:
                raise StaleState("The course changed or was already restored; preview the restore again") from error
            if current != plan:
                raise StaleState("The course or its work changed; preview the restore again")
            record = self.setting(f"deleted_course:{plan.course.id}")
            for item in plan.items:
                self._write_item(revise(item), item.revision)
            for candidate in plan.candidates:
                self.db.execute(
                    "UPDATE candidates SET decision='pending' WHERE id=? AND decision='discarded'", (candidate.id,)
                )
            for source_id in record["schedules"] if record else []:
                self.db.execute("UPDATE meeting_proposals SET reviewed=0 WHERE source_id=?", (source_id,))
            self.db.execute(
                "UPDATE courses SET data=? WHERE id=?", (encode(replace(plan.course, deleted=False)), plan.course.id)
            )
            self.db.execute("DELETE FROM settings WHERE key=?", (f"deleted_course:{plan.course.id}",))
            if not self.course_or_none(self.setting("course")):
                self.db.execute(
                    "INSERT INTO settings VALUES ('course', ?) ON CONFLICT(key) DO UPDATE SET data=excluded.data",
                    (json.dumps(plan.course.id),),
                )

    def removed_sources(self, course_id: str) -> list[Source]:
        rows = self.db.execute(
            "SELECT s.data FROM sources s JOIN removed_sources r ON r.source_id=s.id "
            "WHERE s.course_id=? ORDER BY s.version",
            (course_id,),
        ).fetchall()
        return [source for row in rows if (source := self._read("source", "removed", row[0], Source.from_data))]

    def preview_source_restore(self, source_id: str) -> SourceRestoration:
        """Exactly what undoing a syllabus removal will change; reads only."""
        row = self.db.execute("SELECT record FROM removed_sources WHERE source_id=?", (source_id,)).fetchone()
        if row is None:
            raise ValueError("This syllabus is not removed")
        source = self.source(source_id)
        record = json.loads(row[0]) if row[0] else None
        proposals = self.db.execute(
            "SELECT id,data FROM candidates WHERE source_id=? AND decision='discarded' ORDER BY rowid", (source_id,)
        ).fetchall()
        candidates = tuple(
            item
            for cid, data in proposals
            if (record is None or cid in record["dismissed"])
            and (item := self._read("proposal", cid, data, WorkItem.from_data))
        )
        items = []
        for item_id, revision in record["removed"] if record else []:
            saved = self.db.execute("SELECT data FROM items WHERE id=?", (item_id,)).fetchone()
            item = self._read("item", item_id, saved[0], WorkItem.from_data) if saved else None
            if item and item.review_status == "removed" and item.revision == revision:
                items.append(item)
        meeting = self.db.execute("SELECT reviewed FROM meeting_proposals WHERE source_id=?", (source_id,)).fetchone()
        reopen = bool(meeting and meeting[0] and record and record["meeting_reviewed"] == 0)
        return SourceRestoration(source, candidates, tuple(items), reopen, record is None)

    def restore_source(self, plan: SourceRestoration) -> None:
        """Undo a syllabus removal atomically; work removed on purpose stays removed."""
        with self.db:
            self._begin()
            try:
                current = self.preview_source_restore(plan.source.id)
            except ValueError as error:
                raise StaleState("Syllabus was already restored; preview the restore again") from error
            if current != plan:
                raise StaleState("Syllabus or work changed; preview the restore again")
            source_id = plan.source.id
            self.db.execute("DELETE FROM removed_sources WHERE source_id=?", (source_id,))
            for candidate in plan.candidates:
                self.db.execute(
                    "UPDATE candidates SET decision='pending' WHERE id=? AND decision='discarded'", (candidate.id,)
                )
            if plan.reopen_schedule:
                self.db.execute("UPDATE meeting_proposals SET reviewed=0 WHERE source_id=?", (source_id,))
            for item in plan.items:
                self._write_item(revise(item), item.revision)

    def import_candidates(
        self, source: Source, items: tuple[WorkItem, ...], meetings: MeetingProposal | None = None
    ) -> Source:
        """Source and inbox are one transaction, including duplicate detection."""
        with self.db:
            self._begin()
            existing = self.find_source(source.course_id, source.digest)
            if existing:
                self.require_active_source(existing.id)
                if meetings and existing.id == meetings.source_id:
                    self._insert_meetings(meetings)
                return existing
            source = self._insert_source(source)
            for item in items:
                if item.course_id != source.course_id or any(e.source_id != source.id for e in item.evidence):
                    raise ValueError("Candidate evidence must refer to its source and course")
                self.db.execute(
                    "INSERT INTO candidates(id,source_id,data) VALUES (?, ?, ?)", (item.id, source.id, encode(item))
                )
            if meetings:
                self._insert_meetings(meetings)
        return source

    def _insert_meetings(self, proposal: MeetingProposal) -> None:
        source = self.source(proposal.source_id)
        if source.course_id != proposal.course_id:
            raise ValueError("Meeting evidence must refer to its source and course")
        self.db.execute(
            "INSERT OR IGNORE INTO meeting_proposals(source_id,data,reviewed) VALUES (?,?,?)",
            (proposal.source_id, encode(proposal), int(not proposal.patterns and not proposal.dated)),
        )

    def meeting_proposals(self, course_id: str, *, include_reviewed: bool = False) -> list[MeetingProposal]:
        rows = self.db.execute(
            "SELECT m.data FROM meeting_proposals m JOIN sources s ON s.id=m.source_id WHERE s.course_id=? AND (m.reviewed=0 OR ?) AND NOT EXISTS (SELECT 1 FROM removed_sources r WHERE r.source_id=s.id) ORDER BY s.version",
            (course_id, include_reviewed),
        )
        return [p for row in rows if (p := MeetingProposal.from_data(json.loads(row[0]))).patterns or p.dated]

    def meeting_scan_complete(self, source_id: str) -> bool:
        return self.db.execute("SELECT 1 FROM meeting_proposals WHERE source_id=?", (source_id,)).fetchone() is not None

    def save_meetings(
        self,
        proposal: MeetingProposal,
        items: tuple[WorkItem, ...],
        expected_items: list[WorkItem],
        course: Course,
        *,
        previously_reviewed: bool = False,
    ) -> None:
        """Save exactly the reviewed new sessions, or roll back the entire batch."""
        with self.db:
            self._begin()
            self.require_active_source(proposal.source_id)
            row = self.db.execute(
                "SELECT data,reviewed FROM meeting_proposals WHERE source_id=?", (proposal.source_id,)
            ).fetchone()
            if row is None or bool(row[1]) != previously_reviewed or row[0] != encode(proposal):
                raise StaleState("Meeting proposal already reviewed or changed")
            if self.items(proposal.course_id) != expected_items or self.course(course.id) != course:
                raise StaleState("Course or work changed; preview meetings again")
            for item in items:
                if item.course_id != course.id or item.kind != "meeting" or item.review_status != "confirmed":
                    raise ValueError("Save only confirmed class sessions for this course")
                if self.meeting_conflicts(item, expected_items):
                    raise StaleState("A class session already exists at this time; review it instead")
                self._write_item(item, None)
            self.db.execute("UPDATE meeting_proposals SET reviewed=1 WHERE source_id=?", (proposal.source_id,))

    def candidates(self, course_id: str) -> list[WorkItem]:
        rows = self.db.execute(
            "SELECT c.id,c.data FROM candidates c JOIN sources s ON c.source_id=s.id WHERE s.course_id=? AND c.decision='pending' ORDER BY c.rowid",
            (course_id,),
        ).fetchall()
        return [item for row in rows if (item := self._read("proposal", row[0], row[1], WorkItem.from_data))]

    def correct_candidate(self, previous: WorkItem, corrected: WorkItem, source: Source) -> None:
        with self.db:
            self._begin()
            if (
                corrected.id != previous.id
                or corrected.course_id != previous.course_id
                or source.course_id != previous.course_id
                or corrected.revision != 1
                or corrected.review_status != "draft"
            ):
                raise ValueError("A proposal correction must retain its identity and draft state")
            self._insert_source(source)
            changed = self.db.execute(
                "UPDATE candidates SET data=? WHERE id=? AND data=? AND decision='pending'",
                (encode(corrected), previous.id, encode(previous)),
            ).rowcount
            if not changed:
                raise StaleState("Proposal changed or was already reviewed")

    def decide_candidate(
        self,
        candidate: WorkItem,
        item: WorkItem | None,
        expected_revision: int | None = None,
        *,
        correction: Source | None = None,
    ) -> None:
        with self.db:
            self._begin()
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
            self.db.execute(
                "UPDATE candidates SET decision=?, item_id=? WHERE id=?",
                ("accepted" if item else "discarded", item.id if item else None, candidate.id),
            )

    def mapping(self, item_id: str, target: str) -> dict[str, Any] | None:
        row = self.db.execute("SELECT data FROM mappings WHERE item_id=? AND target=?", (item_id, target)).fetchone()
        return json.loads(row[0]) if row else None

    def mappings(self) -> list[tuple[str, str, dict[str, Any]]]:
        return [
            (row[0], row[1], json.loads(row[2])) for row in self.db.execute("SELECT item_id,target,data FROM mappings")
        ]

    def save_mapping(
        self,
        item_id: str,
        target: str,
        value: dict[str, Any],
        expected: dict[str, Any] | None,
        revision: int | None = None,
    ) -> None:
        """Compare-and-swap prevents a stale preview/process replacing an operation."""
        with self.db:
            self._begin()
            if self.clear_job(target):
                raise StaleState("Finish or cancel the pending calendar clear before Sync")
            if self.mapping(item_id, target) != expected or (
                revision is not None and self.item(item_id).revision != revision
            ):
                raise StaleState("Sync state changed; preview again")
            self.db.execute(
                "INSERT INTO mappings VALUES (?, ?, ?) ON CONFLICT(item_id,target) DO UPDATE SET data=excluded.data",
                (item_id, target, json.dumps(value, sort_keys=True)),
            )

    def clear_job(self, target: str) -> dict[str, Any] | None:
        return self.setting("calendar_clear:" + target)

    def advance_clear_job(self, target: str, job: dict[str, Any], previous: dict[str, Any] | None) -> None:
        """Journal one clear step in its own short transaction (never held across provider I/O)."""
        with self.clear_transaction(target, previous):
            self.save_clear_job(target, job, previous)

    @contextmanager
    def clear_transaction(self, target: str, expected: dict[str, Any] | None) -> Generator[None, None, None]:
        """Serialize one journal write against the saved clear job (compare-and-swap)."""
        with self.db:
            self._begin()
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
                if entry["mapping"] is not None and (
                    self.mapping(entry["item_id"], target) != entry["mapping"]
                    or self.item(entry["item_id"]).revision != entry["revision"]
                ):
                    raise StaleState("Calendar mapping changed; preview the clear again")
        old = {e["remote"]["id"]: e for e in previous["events"]} if previous else {}
        for entry in job["events"]:
            before = old.get(entry["remote"]["id"], {})
            if entry["status"] != "deleted" or before.get("status") == "deleted" or entry["mapping"] is None:
                continue
            mapping = self.mapping(entry["item_id"], target)
            if mapping is None or mapping != entry["mapping"]:
                raise StaleState("Calendar mapping changed; retry to record the deletion")
            cleared = {
                **mapping,
                "pending": None,
                "deleted": True,
                "version": None,
                "last_payload": None,
                "link": "",
                "cleared_revision": entry["revision"],
                "outcome": "cleared through " + job["cutoff"],
            }
            self.db.execute(
                "UPDATE mappings SET data=? WHERE item_id=? AND target=?",
                (json.dumps(cleared, sort_keys=True), entry["item_id"], target),
            )
        unfinished = any(e["status"] in {"pending", "retry", "deleting"} for e in job["events"])
        self.db.execute(
            "INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET data=excluded.data",
            ("calendar_clear:" + target, json.dumps(job if unfinished else None)),
        )

    def setting(self, key: str) -> Any:
        row = self.db.execute("SELECT data FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def set_setting(self, key: str, value: Any) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET data=excluded.data",
                (key, json.dumps(value)),
            )
