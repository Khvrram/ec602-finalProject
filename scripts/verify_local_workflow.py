"""Local acceptance: independently labeled PDFs plus the no-syllabus journey.

The PDFs are read through the real text/OCR route. Calendar writes are explicitly
simulated in a temporary local database; this does not prove Google delivery.
"""

import argparse
from dataclasses import replace
from datetime import UTC, date, datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from verify_samples import MANIFEST, ExpectedSource, inspect_source
from syllabus_app.application import add_manual, import_file, import_text, merge_candidate, weekly_view
from syllabus_app.domain import Course, confirm, revise
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.sync import RemoteEvent, Target, execute, preview, select_target


class LostResponseSimulation(SimulatedProvider):
    """Deliver one write but lose its reply, just like a network timeout."""

    lost_response = False

    def create(self, target: Target, event_id: str, payload: dict[str, Any]) -> RemoteEvent:
        event = super().create(target, event_id, payload)
        if not self.lost_response:
            self.lost_response = True
            raise TimeoutError("Simulated lost response after the create succeeded")
        return event


def check_sources(store: Store, files: list[Path]) -> None:
    records = json.loads(MANIFEST.read_text(encoding="utf-8"))["sources"]
    supplied = {path.name: path for path in files}
    if len(files) != len(records) or set(supplied) != {r["filename"] for r in records}:
        raise ValueError("Supply each of the three registered PDF files exactly once")
    courses: dict[str, Course] = {}
    for record in records:
        path = supplied[record["filename"]]
        errors = inspect_source(path, ExpectedSource(path.name, record["sha256"], tuple(record["page_routes"])))
        if errors:
            raise ValueError(f"{path.name}: {'; '.join(errors)}")
        key = record["course_key"]
        if key not in courses:
            course = Course.create(key.split("-")[0], "Fall", 2026, "America/New_York")
            store.add_course(course)
            courses[key] = course
        course = courses[key]
        source = import_file(store, course, path)
        candidates = store.candidates(course.id)
        actual = {i.title: (i.kind, i.day, i.start, i.end, i.evidence[0].page) for i in candidates}
        expected = {
            r["title"]: (r["kind"], r["date"], r.get("start_time"), r.get("end_time"), r["page"])
            for r in record["dated_candidates"] + record["undated_candidates"]
        }
        if actual != expected or len(candidates) != len(expected):
            raise ValueError(f"Extraction mismatch for {path.name}: {actual}")
        if tuple("ocr" if value else "text" for value in source.page_ocr) != tuple(record["page_routes"]):
            raise ValueError("Reader route differs from the source labels")
        existing = {i.title: i for i in store.items(course.id)}
        for candidate in candidates:
            if candidate.title in existing:
                previous = existing[candidate.title]
                merged = merge_candidate(store, candidate, previous, False)
                fields = ("id", "day", "start", "end", "important", "tags", "done", "reminder_minutes")
                if any(getattr(merged, field) != getattr(previous, field) for field in fields):
                    raise ValueError("Re-import lost identity, corrections or organization")
            else:
                store.decide_candidate(candidate, candidate)
                draft = revise(
                    candidate,
                    important=True,
                    tags=("acceptance",),
                    done=candidate.title == "Midterm exam",
                    reminder_minutes=5,
                )
                store.save_item(draft, candidate.revision)
        if import_file(store, course, path).id != source.id or store.candidates(course.id):
            raise ValueError("Repeat import was not idempotent")
        # Renaming identical bytes must also leave the saved edits and IDs alone.
        with TemporaryDirectory(prefix="syllabus-renamed-") as renamed_directory:
            renamed = Path(renamed_directory) / "renamed.pdf"
            renamed.write_bytes(path.read_bytes())
            before = store.items(course.id)
            if import_file(store, course, renamed).id != source.id or store.items(course.id) != before:
                raise ValueError("Renamed source duplicated work or lost saved edits")
        print(
            f"PASS {path.name}: {len(record['dated_candidates'])} dated, {len(record['undated_candidates'])} undated; page routes/evidence match; repeat import preserved identity"
        )
    if len(store.items()) != 6:  # EC602 exams and its undated final project, plus three EC719 items
        raise ValueError("The two snapshots duplicated work or a source item was lost")


def check_reviewed_sources(directory: Path) -> None:
    """Continue the real imported items through review, restart and simulated send."""
    store = Store(directory / "work.sqlite3")
    provider = SimulatedProvider(directory / "source-remote.sqlite3")
    try:
        for course in store.courses():
            custom = replace(course, color="9" if course.name == "EC602" else "10")
            store.update_course(custom, course)
            for item in store.items(course.id):
                if not item.important or item.tags != ("acceptance",) or item.reminder_minutes != 5:
                    raise ValueError("Organization did not survive save/reload/re-import")
                if item.day:
                    store.save_item(confirm(item, custom), item.revision)
        expected = store.items()
        store.close()
        store = Store(directory / "work.sqlite3")
        if store.items() != expected:
            raise ValueError("Review state did not survive restart")
        view = weekly_view(store, datetime(2026, 12, 8, tzinfo=UTC), "America/New_York", date(2026, 12, 15))
        if len(view.week) != 1 or len(view.needs_dates) != 4:
            raise ValueError("Weekly review lost the final exam or invented dates for undated items")
        target = select_target(store, provider, "primary")
        plan = preview(store, provider)
        if len(plan.operations) != 2:
            raise ValueError("Only the two confirmed exams should be eligible")
        if any(result.status != "success" for result in execute(store, provider, plan)):
            raise ValueError("Simulated source sync failed")
        if preview(store, provider).operations:
            raise ValueError("Repeat source sync was not empty")
        for item in store.items():
            mapping = store.mapping(item.id, target.key)
            if not item.day:
                if mapping:
                    raise ValueError("Undated work acquired a remote event")
                continue
            if not mapping:
                raise ValueError("Confirmed exam has no mapping")
            event = provider.get(target, mapping["remote_id"])
            if not event or event.payload["colorId"] != "9":
                raise ValueError("Course color was not delivered")
            alarms = [] if item.done else [{"method": "popup", "minutes": 5}]
            if event.payload["reminders"]["overrides"] != alarms:
                raise ValueError("Done/reminder state was not delivered")
        print(
            "PASS real-source review: organization/confirm/restart, course color, done/reminder, week, two simulated events; the four undated items stay undated; repeat sync empty"
        )
    finally:
        provider.close()
        store.close()


def check_no_syllabus(directory: Path) -> None:
    store = Store(directory / "work.sqlite3")
    provider = LostResponseSimulation(directory / "remote.sqlite3")
    try:
        course = Course.create("No syllabus", "Fall", 2026, "America/New_York")
        store.add_course(course)
        original = add_manual(store, course, "Project outline")
        organized = revise(original, important=True, done=True, tags=("team",), reminder_minutes=60)
        store.save_item(organized, original.revision)
        store.close()
        store = Store(directory / "work.sqlite3")
        if store.item(original.id) != organized:
            raise ValueError("State did not survive restart")
        custom = replace(course, color="11")
        store.update_course(custom, course)
        import_text(store, custom, "Update: Project outline is due November 24, 2026 at 18:00.")
        proposal = store.candidates(course.id)[0]
        merged = merge_candidate(store, proposal, store.item(original.id), True)
        approved = confirm(merged, custom)
        store.save_item(approved, merged.revision)
        target = select_target(store, provider, "primary")
        plan = preview(store, provider)
        if len(plan.operations) != 1 or plan.operations[0].kind != "create":
            raise ValueError("Unexpected no-syllabus sync preview")
        first = execute(store, provider, plan)
        pending = store.mapping(original.id, target.key)
        if first[0].status != "retry" or not pending or not pending["pending"]:
            raise ValueError("The uncertain write was not retained for retry")
        store.close()
        store = Store(directory / "work.sqlite3")
        outcome = execute(store, provider, preview(store, provider))
        mapping = store.mapping(original.id, target.key)
        if outcome[0].status != "success" or preview(store, provider).operations or not mapping:
            raise ValueError("Repeat simulation sync did not settle")
        if (
            mapping["remote_id"] != pending["remote_id"]
            or provider.db.execute("SELECT count(*) FROM events").fetchone()[0] != 1
        ):
            raise ValueError("Retry changed identity or duplicated the event")
        print(
            "PASS lost-response retry: pending write survived reopen; same remote identity, one event, then no changes"
        )
        event = provider.get(target, mapping["remote_id"])
        if not event or event.payload["colorId"] != "11" or "[Done]" not in event.payload["summary"]:
            raise ValueError("Organization was lost in the simulated event")
        if event.payload["reminders"]["overrides"]:
            raise ValueError("Done work retained an active reminder")
        for name, content in [("invalid.pdf", b"%PDF-1.7\nnot a valid PDF body\n"), ("empty.txt", b"")]:
            path = directory / name
            path.write_bytes(content)
            try:
                import_file(store, custom, path)
            except ValueError:
                print(f"PASS {name}: readable failure; no import or calendar side effect")
            else:
                raise ValueError(f"{name} was incorrectly accepted")
        print(
            "PASS no-syllabus journey: restart, later date on same task, organization/evidence preserved, confirmed primary-target preview, simulated send and duplicate-free repeat"
        )
    finally:
        provider.close()
        store.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="syllabus-sprint2-") as temporary:
        directory = Path(temporary)
        store = Store(directory / "work.sqlite3")
        try:
            check_sources(store, args.files)
        finally:
            store.close()
        check_reviewed_sources(directory)
        check_no_syllabus(directory / "no-syllabus")
    print("Local acceptance passed. No Google writes were performed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
