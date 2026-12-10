"""Plain-mode test scripts choose menu entries by label, so menu changes fail with the menu in view (#116)."""

from contextlib import closing
from pathlib import Path

import pytest

from plain import Pick, Script, run_plain
from syllabus_app.domain import Course
from syllabus_app.store import Store
from syllabus_app.terminal import Terminal


@pytest.fixture
def store(tmp_path: Path):
    with closing(Store(tmp_path / "work.sqlite3")) as opened:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        opened.add_course(course)
        opened.set_setting("course", course.id)
        yield opened


def test_a_reordered_main_menu_still_reaches_the_same_screens(store, monkeypatch) -> None:
    original = Terminal.home_actions
    monkeypatch.setattr(Terminal, "home_actions", lambda self: list(reversed(original(self))))
    transcript = run_plain(store, [Pick("Weekly review"), "", "2026-12-10", "", "no", Pick("Quit")])
    assert "Week of 2026-12-07 through 2026-12-13" in transcript


def test_a_removed_menu_entry_fails_with_its_label_and_the_menu_that_was_shown(store, monkeypatch) -> None:
    original = Terminal.home_actions
    monkeypatch.setattr(Terminal, "home_actions", lambda self: [a for a in original(self) if a[0] != "Sync"])
    with pytest.raises(AssertionError, match=r"'Sync' was not found.*Courses.*Export ICS"):
        run_plain(store, [Pick("Sync"), Pick("Quit")])


def test_unused_answers_and_exhausted_answers_are_both_reported(store) -> None:
    with pytest.raises(AssertionError, match="unused scripted answers starting at 'extra'"):
        run_plain(store, [Pick("Quit"), "extra"])
    with pytest.raises(AssertionError, match="scripted answers ended at"):
        run_plain(store, [Pick("Courses")])


def test_script_records_prompts_with_the_answers_given() -> None:
    script = Script(["yes"])
    assert script.read("Save? ") == "yes" and script.text == "Save? yes"
