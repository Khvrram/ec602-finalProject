"""Piped plain mode must survive titles the Windows code page cannot print (#101)."""

from contextlib import closing
import os
from pathlib import Path
import subprocess
import sys

import pytest

from syllabus_app.application import add_manual
from syllabus_app.domain import Course
from syllabus_app.store import Store

TITLE = "Lab 3 — résumé ✅"


@pytest.mark.parametrize("encoding", ["cp1252", "ascii", "utf-8"])
def test_piped_plain_lists_unicode_titles_without_crashing(tmp_path: Path, encoding: str) -> None:
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        add_manual(store, course, TITLE, "2026-12-09")
        add_manual(store, course, "Second item", "2026-12-10")
    env = {**os.environ, "PYTHONIOENCODING": encoding, "PYTHONUTF8": "0", "LOCALAPPDATA": str(tmp_path / "local")}
    result = subprocess.run(
        [sys.executable, "-I", "-m", "syllabus_app", "--plain", "--simulate", "--data-dir", str(tmp_path)],
        input="3\n2\n/back\n8\n".encode("utf-8"),
        capture_output=True,
        env=env,
        timeout=60,
        check=False,
        cwd=Path(__file__).resolve().parents[1],
    )
    output = result.stdout.decode("utf-8", errors="replace")
    # The script ends inside the Saved work list, so "input ended mid-action" exits 1 on purpose (#163).
    assert result.returncode == 1 and not result.stderr, result.stderr.decode("utf-8", errors="replace")
    assert "Could not complete that step" not in output and "charmap" not in output
    assert "Second item" in output and "Lab 3" in output
    assert "—" in output and "✅" in output  # Menu dashes and the emoji arrive as UTF-8, not mojibake.
