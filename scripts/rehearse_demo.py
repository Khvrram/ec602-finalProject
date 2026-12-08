"""Rehearse the real terminal menus with synthetic inputs and a local calendar.

No Google connection, credentials or notifications are used. A new output folder
retains the transcript, synthetic source and SQLite workspace for manual practice.
"""

import argparse
from datetime import datetime
import json
from pathlib import Path
import subprocess

from syllabus_app.domain import zone
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.sync import preview
from syllabus_app.terminal import Terminal

ROOT = Path(__file__).resolve().parents[1]


def run_demo(directory: Path) -> dict[str, object]:
    """Refuse existing output, then exercise import through persisted repeat Sync."""
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    source = directory / "demo-syllabus.txt"
    source.write_text((ROOT / "examples/demo-syllabus.txt").read_text(encoding="utf-8"), encoding="utf-8")
    workspace = directory / "workspace"
    store = Store(workspace / "work.sqlite3")
    provider = SimulatedProvider(workspace / "simulation.sqlite3")
    transcript = ["REHEARSAL — SIMULATION ONLY. No Google writes or notification delivery."]
    now = datetime(2026, 12, 14, 12, tzinfo=zone("America/New_York"))

    def session(title: str, answers: list[str]) -> None:
        transcript.append(f"\n=== {title} ===")
        entries = iter(answers)

        def read(prompt: str) -> str:
            try:
                answer = next(entries)
            except StopIteration as error:
                raise AssertionError(f"{title}: answers ended at {prompt!r}; inspect transcript.txt") from error
            transcript.append(prompt + answer)
            return answer

        before = len(transcript)
        Terminal(store, provider, read=read, write=transcript.append, now=lambda: now).run()
        assert next(entries, None) is None, "The menu flow changed; review unused answers"
        assert not any("Could not complete" in line for line in transcript[before:]), title

    try:
        session("1. Create, import, correct, organize and confirm", [
            "1", "1", "DEMO 101", "Fall", "2026", "America/New_York", "yes",
            "1", "3", "", "", "", "", "9", "", "", "yes", "yes",
            "2", "1", str(source),
            "3", "1", "1", "5", "Assignment Alpha", "assignment", "2026-12-16", "18:00", "-", "yes",
            "3", "1", "1", "1",  # Keep corrected Alpha.
            "3", "1", "1", "1",  # Keep undated outline.
            "3", "2", "1", "2", "yes", "demo", "no", "10", "yes",
            "3", "2", "1", "3", "yes", "8",
        ])
        alpha, outline = store.items()
        assert (alpha.title, alpha.day, alpha.start, alpha.review_status) == (
            "Assignment Alpha", "2026-12-16", "18:00", "confirmed",
        )
        assert outline.day is None and outline.date_status == "needs_date"

        session("2. No syllabus, then a later announcement", [
            "1", "1", "DEMO 102", "Fall", "2026", "America/New_York", "yes",
            "1", "3", "", "", "", "", "10", "", "", "yes", "yes",
            "2", "3", "Project report", "assignment", "-", "yes", "8",
        ])
        report_id = store.items()[-1].id
        session("3. Merge the date into the same manual task", [
            "2", "2", "Project report due December 17, 2026.", ".",
            "3", "1", "1", "2", "1", "2", "yes",
            "3", "2", "1", "3", "yes", "8",
        ])
        assert len(store.items()) == 3 and store.item(report_id).day == "2026-12-17"

        session("4. Choose primary, preview, Sync and repeat", [
            "5", "1", "1", "yes", "6", "yes", "6", "8",
        ])
        assert len(store.mappings()) == 2 and not preview(store, provider).operations
        original_ids = {item_id: mapping["remote_id"] for item_id, _, mapping in store.mappings()}
        session("5. Weekly review, done status and reminder cancellation", [
            "4", "America/New_York", "2026-12-16", "yes", "no",
            "1", "2", "1",
            "3", "2", "1", "2", "yes", "demo", "yes", "10", "yes",
            "3", "2", "1", "3", "yes", "6", "yes", "6", "8",
        ])
        saved = store.items()
        store.close()
        store = Store(workspace / "work.sqlite3")
        assert store.items() == saved
        session("6. Restart and re-import without losing edits", [
            "2", "1", str(source),
            "4", "America/New_York", "2026-12-16", "yes", "no", "6", "8",
        ])
        assert len(store.items()) == 3 and not any(store.candidates(course.id) for course in store.courses())
        assert {item_id: mapping["remote_id"] for item_id, _, mapping in store.mappings()} == original_ids
        plan = preview(store, provider)
        assert not plan.operations
        for item_id, _, mapping in store.mappings():
            remote = provider.get(plan.target, mapping["remote_id"])
            assert remote is not None
            if item_id == alpha.id:
                assert remote.payload["colorId"] == "9" and "[Done]" in remote.payload["summary"]
                assert remote.payload["reminders"]["overrides"] == []
            else:
                assert remote.payload["colorId"] == "10" and remote.payload["start"] == {"date": "2026-12-17"}
        assert provider.db.execute("SELECT count(*) FROM events").fetchone()[0] == 2
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, text=True, encoding="utf-8", capture_output=True).stdout.strip()
        status = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, check=True, text=True, encoding="utf-8", capture_output=True).stdout
        summary: dict[str, object] = {
            "mode": "simulation", "commit": head, "working_tree_dirty": bool(status),
            "clock": now.isoformat(), "courses": len(store.courses()),
            "saved_items": len(store.items()), "needs_dates": sum(item.day is None for item in store.items()),
            "simulated_events": len(original_ids), "repeat_operations": len(plan.operations),
            "later_date_preserved_id": store.item(report_id).id == report_id,
            "google_delivery_observed": False, "notification_observed": False,
        }
        (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        return summary
    finally:
        try:
            (directory / "transcript.txt").write_text("\n".join(transcript) + "\n", encoding="utf-8")
        finally:
            provider.close()
            store.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("output/demo-rehearsal"), help="A NEW folder; existing folders are never overwritten")
    args = parser.parse_args()
    try:
        result = run_demo(args.output)
    except FileExistsError:
        parser.error("Output already exists; choose a new --output folder to preserve the earlier rehearsal")
    print(json.dumps(result, indent=2))
    print(f"PASS simulated terminal rehearsal. Transcript/workspace: {args.output.resolve()}")
    print("This is not a Google Calendar recording or a delivered notification.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
