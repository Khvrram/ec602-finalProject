"""The published rehearsal must remain usable and must not overwrite prior work."""

import json
from pathlib import Path

import pytest

from scripts.rehearse_demo import run_demo
from syllabus_app.store import Store


def test_rehearsal_reaches_documented_saved_state(tmp_path: Path) -> None:
    output = tmp_path / "Demo with spaces caf\u00e9"
    summary = run_demo(output)
    assert summary["mode"] == "simulation"
    assert (summary["courses"], summary["saved_items"], summary["needs_dates"], summary["simulated_events"]) == (2, 3, 1, 2)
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
