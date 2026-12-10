"""Lower-severity interface findings from the final audit (#162, #163): each one has a regression test."""

import io
import os
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from plain import Pick, run_plain
from syllabus_app import terminal
from syllabus_app.application import add_manual, import_text
from syllabus_app.domain import Course, revise
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.sync import select_target
from syllabus_app.terminal import Terminal
from syllabus_app.tui import InteractiveTerminal
from test_tui import choose, fill, wait_for, wait_prompt, workspace
from test_tui_actions import drive, open_store, said

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def ws(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    yield store, course
    store.close()


def remove_work(store, item):
    return run_plain(
        store, [Pick("Review"), Pick("Saved work"), Pick("[DEMO/"), Pick("Remove"), "", Pick("Quit")]
    ), store.item(item.id)


def test_removing_work_twice_says_already_removed_and_the_first_removal_adds_no_google_remark(ws):
    store, course = ws
    item = add_manual(store, course, "Report", "2026-12-09", reviewed=True)
    out, removed = remove_work(store, item)
    assert removed.review_status == "removed" and "keeps the earlier details" not in out
    out = run_plain(store, [Pick("Review"), Pick("Removed work"), Pick("[DEMO/"), Pick("Remove"), Pick("Quit")])
    assert "Already removed; nothing to change." in out and store.item(item.id).revision == removed.revision


def test_reimporting_the_same_pasted_text_says_it_was_already_imported(ws):
    store, _ = ws
    text = ["Quiz 1 due October 5, 2026", "."]
    first = run_plain(store, [Pick("Import / Add work"), Pick("Paste"), *text, Pick("Quit")])
    assert "already imported" not in first and "1 pending work suggestion (" in first
    again = run_plain(store, [Pick("Import / Add work"), Pick("Paste"), *text, Pick("Quit")])
    assert "This file was already imported (version 1); nothing new was added." in again


def test_removed_syllabus_hints_name_the_real_restore_path(ws):
    store, course = ws
    source = import_text(store, course, "Final exam December 15, 2026", "ec602_syl.pdf")
    store.remove_source(store.preview_source_removal(source.id))
    out = run_plain(store, [Pick("Courses"), Pick("Syllabi"), Pick("Quit")])
    assert (
        "removed syllabus(es) can be brought back with Courses > More course actions > Restore a removed syllabus"
        in out
    )
    with pytest.raises(ValueError, match="Courses > More course actions > Restore a removed syllabus"):
        store.require_active_source(source.id)


def test_plain_match_hint_names_plain_menu_entries(ws):
    store, course = ws
    add_manual(store, course, "Exam 1", "2026-12-15", "17:00", kind="exam", reviewed=True)
    import_text(store, course, "Midterm 1 on December 16, 2026 at 18:00.")
    out = run_plain(
        store, [Pick("Review"), Pick("Import proposals"), Pick("Midterm"), Pick("Keep and confirm"), Pick("Quit")]
    )
    assert "Use Match to existing work, or Correct proposal before keeping or merging." in out
    assert "Custom / fix" not in out


def test_interface_specific_remote_change_hint():
    assert "Review > Saved work" in Terminal.conflict_hint and "My work" not in Terminal.conflict_hint
    assert (
        "My work / edit dates" in InteractiveTerminal.conflict_hint and "Custom / fix" in InteractiveTerminal.match_hint
    )


def run_cli(*args: str, data: bytes = b"") -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-m", "syllabus_app", *args],
        cwd=ROOT,
        input=data,
        capture_output=True,
        timeout=120,
        env={**os.environ, "PYTHONUTF8": "1"},
    )


def test_empty_data_dir_and_a_file_as_data_dir_are_refused_with_a_plain_message(tmp_path):
    empty = run_cli("--plain", "--data-dir", "")
    assert empty.returncode == 2 and b"--data-dir needs a folder path" in empty.stderr
    target = tmp_path / "afile"
    target.write_text("x")
    result = run_cli("--plain", "--data-dir", str(target))
    assert result.returncode == 1 and b"is a file, not a folder" in result.stderr and b"WinError" not in result.stderr


def test_utf8_bom_on_stdin_is_not_part_of_the_first_answer(tmp_path):
    result = run_cli("--plain", "--simulate", "--data-dir", str(tmp_path / "ws"), data=b"\xef\xbb\xbf8\n")
    out = result.stdout.decode("utf-8")
    assert "Choose a number" not in out and "Saved work is ready for next time." in out and result.returncode == 0


def test_utf16_stdin_is_explained_instead_of_looping(tmp_path):
    result = run_cli("--plain", "--simulate", "--data-dir", str(tmp_path / "ws"), data="8\n".encode("utf-16"))
    out = result.stdout.decode("utf-8")
    assert "looks like UTF-16" in out and out.count("Choose a number") <= 1


def drive_terminal(store, answers, exception):
    """Run the plain terminal on scripted answers that end in `exception` (EOF or Ctrl+C)."""
    script = iter(answers)

    def read(prompt: str) -> str:
        try:
            return next(script)
        except StopIteration:
            raise exception from None

    return Terminal(store, None, read=read, write=lambda text: None).run()


def test_exit_codes_tell_a_finished_session_from_one_cut_off_mid_prompt(ws):
    store, _ = ws
    assert drive_terminal(store, [], EOFError()) == 0  # input ended at the main menu: nothing was in progress
    assert drive_terminal(store, ["1", "2"], EOFError()) == 1  # Courses > Select course: input ends at its prompt
    assert drive_terminal(store, ["1", "2"], KeyboardInterrupt()) == 130
    assert InteractiveTerminal.interrupted_code(130) == 0  # closing the window is a normal exit


def test_clear_through_without_a_calendar_uses_the_same_message_in_practice_mode(tmp_path):
    result = run_cli(
        "--plain", "--simulate", "--data-dir", str(tmp_path / "ws"), "--clear-through", "2026-12-31", data=b""
    )
    out = result.stdout.decode("utf-8")
    assert "Cannot clear the calendar: Connect and select a calendar through Connections" in out
    assert "Could not open the application" not in out


def test_manual_class_overlapping_a_saved_class_is_asked_about(ws):
    store, course = ws
    add_manual(store, course, "Lecture", "2026-09-03", "13:30", "15:15", kind="meeting", reviewed=True)
    add_new = [Pick("Import / Add work"), Pick("Add manually"), "Lab", "meeting", "2026-09-03", "14:00", "15:00"]
    out = run_plain(store, [*add_new, "", Pick("Quit")])  # Enter: the default keeps the saved class only
    assert "A saved class already overlaps that time on 2026-09-03" in out
    assert "Not saved — the existing class was kept." in out and len(store.items()) == 1
    out = run_plain(store, [*add_new, "yes", "yes", Pick("Quit")])
    assert len(store.items()) == 2


def test_ics_write_failure_is_explained_without_raw_errors(ws, tmp_path, monkeypatch):
    store, course = ws
    add_manual(store, course, "Report", "2026-12-09", "15:00", reviewed=True)

    def refuse(path, content):
        raise PermissionError(13, "Access is denied", "tmp123 -> out.ics")

    monkeypatch.setattr(terminal, "save_calendar", refuse)
    out = run_plain(store, [Pick("Export ICS"), str(tmp_path / "out.ics"), "", Pick("Quit")])
    assert "Could not write" in out and "Access is denied" in out and "nothing was exported" in out
    assert "tmp123" not in out and "[WinError" not in out


def test_a_single_choice_is_not_described_as_a_range_and_progress_is_flushed(ws, monkeypatch):
    store, _ = ws
    lines: list[str] = []
    answers = iter(["9", "1"])
    plain = Terminal(store, None, read=lambda _: next(answers), write=lines.append)
    assert plain.choose("Only", ["Just one"]) == 0
    assert "Type 1 to choose the only option, or /back." in lines and not any("from 1 to 1" in x for x in lines)

    class Pipe(io.StringIO):
        flushed = 0

        def flush(self) -> None:
            self.flushed += 1

    pipe = Pipe()
    monkeypatch.setattr(sys, "stdout", pipe)
    terminal.print_line("Reading page 1 of 3")
    assert pipe.flushed == 1


def test_deleting_the_selected_course_switches_to_another_one(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    try:
        first, second = (
            Course.create("AAA", "Fall", 2026, "America/New_York"),
            Course.create("BBB", "Fall", 2026, "America/New_York"),
        )
        store.add_course(first)
        store.add_course(second)
        store.set_setting("course", first.id)
        out = run_plain(
            store,
            [Pick("Courses"), Pick("More course actions"), Pick("Delete this course"), "yes", Pick("Quit")],
        )
        assert "Switched to BBB, your next course." in out
        assert store.setting("course") == second.id
    finally:
        store.close()


def test_text_import_does_not_mention_ocr_and_pdf_import_does(ws, tmp_path):
    store, course = ws
    note = tmp_path / "notes.txt"
    note.write_text("Quiz 1 due October 5, 2026", encoding="utf-8")
    out = run_plain(store, [Pick("Import / Add work"), Pick("PDF or UTF-8"), str(note), Pick("Quit")])
    assert "Reading notes.txt. Saved work is not affected." in out and "OCR" not in out


def test_clear_without_a_selected_calendar_explains_before_asking_for_a_date(ws, tmp_path):
    store, _ = ws
    with closing(SimulatedProvider(tmp_path / "remote.sqlite3")) as provider:
        out = run_plain(store, [Pick("Connections"), Pick("Clear app events"), Pick("Quit")], provider)
    assert "Connect and select a calendar through Connections before clearing it" in out
    assert "Clear through date" not in out


def test_search_hint_only_appears_when_there_is_a_search_box(tmp_path):
    workspace(tmp_path)

    async def journey(app, pilot):
        home = app.active_request.prompt
        assert "Ctrl+F" in home.hint  # thirteen choices: the search box exists
        await choose(app, pilot, "Courses / colors")
        small = await wait_prompt(app, pilot, "Courses")
        assert len(small.prompt.options) <= 8 and "Ctrl+F" not in small.prompt.hint
        await pilot.press("escape")
        await wait_prompt(app, pilot, home=True)

    drive(tmp_path, journey)


def test_down_in_the_search_box_moves_the_highlight(tmp_path):
    workspace(tmp_path)

    async def journey(app, pilot):
        from textual.widgets import OptionList

        await pilot.press("ctrl+f")
        await pilot.press(*"s")  # several Home entries contain an s
        choices = app.query_one(OptionList)
        first = choices.highlighted
        await pilot.press("down")
        await wait_for(pilot, lambda: choices.highlighted != first, "the highlight to move")
        assert app.focused.id == "filter"

    drive(tmp_path, journey)


def test_tui_class_added_by_hand_that_overlaps_is_asked_about(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        add_manual(store, course, "Lecture", "2026-09-03", "13:30", "15:15", kind="meeting", reviewed=True)

    async def journey(app, pilot):
        await pilot.press("enter")  # Add exam or special date
        await wait_prompt(app, pilot, "Add exam")
        app.query_one("#kind").value = "meeting"
        await fill(app, pilot, title="Lab", day="2026-09-03", start="14:00", end="15:00")
        request = await wait_prompt(app, pilot, "Save an overlapping class anyway")
        assert request.prompt.selected == 1
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Not saved — the existing class was kept.")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert len(store.items()) == 1
