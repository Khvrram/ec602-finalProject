"""The published rehearsal must remain usable and must not overwrite prior work."""

import json
from pathlib import Path
import subprocess

import pytest

from scripts import rehearse_demo
from scripts.rehearse_demo import Pick, run_demo
from syllabus_app.store import Store


def test_rehearsal_reaches_documented_saved_state(tmp_path: Path) -> None:
    output = tmp_path / "Demo with spaces caf\u00e9"
    summary = run_demo(output)
    assert summary["mode"] == "simulation"
    assert (summary["courses"], summary["saved_items"], summary["needs_dates"], summary["simulated_events"]) == (
        2,
        3,
        1,
        2,
    )
    assert summary["repeat_operations"] == 0 and summary["later_date_preserved_id"] is True
    assert not summary["google_delivery_observed"] and not summary["notification_observed"]
    assert json.loads((output / "summary.json").read_text(encoding="utf-8")) == summary
    transcript = (output / "transcript.txt").read_text(encoding="utf-8")
    assert "SIMULATION ONLY" in transcript and "No approved changes" in transcript
    store = Store(output / "workspace/work.sqlite3")
    try:
        items = {item.title: item for item in store.items()}
        assert items["Assignment Alpha"].important and items["Assignment Alpha"].done
        assert items["Assignment Alpha"].day == "2026-12-16"
        assert items["Assignment Alpha"].tags == ("demo",)
        assert items["Project outline"].day is None
        assert items["Project report"].day == "2026-12-17"
        assert store.setting("google_client") is None
    finally:
        store.close()


def test_existing_rehearsal_is_preserved(tmp_path: Path) -> None:
    marker = tmp_path / "keep.txt"
    marker.write_text("existing work", encoding="utf-8")
    with pytest.raises(FileExistsError):
        run_demo(tmp_path)
    assert marker.read_text(encoding="utf-8") == "existing work"
    assert list(tmp_path.iterdir()) == [marker]


def test_rehearsal_runs_without_git_metadata(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A downloaded ZIP has no .git folder; the stamp must degrade instead of failing the run."""

    def no_repository(command, **kwargs):
        raise subprocess.CalledProcessError(128, command)

    monkeypatch.setattr(rehearse_demo.subprocess, "run", no_repository)
    summary = run_demo(tmp_path / "zip rehearsal")
    assert summary["commit"] == "unavailable" and summary["working_tree_dirty"] is None
    assert summary["saved_items"] == 3


def test_rehearsal_runs_when_git_is_not_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(command, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(rehearse_demo.subprocess, "run", missing)
    assert rehearse_demo.git_stamp() == ("unavailable", None)


MENU = ["Main menu", "  1. Courses", "  2. Import / Add work", "  3. Review / Organize / Needs dates", "  4. Quit"]


def test_pick_chooses_by_label_even_after_the_menu_is_reordered() -> None:
    reordered = [
        "Main menu",
        "  1. Quit",
        "  2. Review / Organize / Needs dates",
        "  3. Courses",
        "  4. Import / Add work",
    ]
    assert Pick("Courses").resolve("Number (or /back): ", MENU) == "1"
    assert Pick("Courses").resolve("Number (or /back): ", reordered) == "3"
    assert Pick("Review").resolve("Number (or /back): ", reordered) == "2"


def test_pick_only_reads_the_most_recent_menu() -> None:
    transcript = [*MENU, "Number (or /back): 1", "Courses", "  1. Create course", "  2. Select course"]
    assert Pick("Select course").resolve("Number (or /back): ", transcript) == "2"


def test_pick_reports_missing_and_ambiguous_labels_with_the_menu() -> None:
    with pytest.raises(AssertionError, match=r"'Sync' was not found.*1\. Courses.*4\. Quit"):
        Pick("Sync").resolve("Number (or /back): ", MENU)
    with pytest.raises(AssertionError, match="ambiguous"):
        Pick("R").resolve("Number (or /back): ", [*MENU, "  5. Review again"])
    with pytest.raises(AssertionError, match="Expected a numbered menu"):
        Pick("Courses").resolve("Course name/code: ", MENU)
    with pytest.raises(AssertionError, match="no numbered menu was shown"):
        Pick("Courses").resolve("Number (or /back): ", ["Nothing to choose"])
