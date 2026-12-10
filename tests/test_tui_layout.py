"""Layouts at small terminal sizes, keyboard paths and the file picker (#102, #107, #108)."""

import asyncio
from pathlib import Path

import pytest
from textual.widgets import Button, Checkbox, Input, OptionList, RichLog, Static

from syllabus_app.tui import CalendarApp
from syllabus_app.tui_widgets import CandidateTree, FilePicker
from test_tui import quit_app, settle, wait_for, wait_prompt, workspace


def run(tmp_path, size, journey):
    workspace(tmp_path)

    async def main():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=size) as pilot:
            await wait_prompt(app, pilot, home=True)
            await journey(app, pilot)
            await quit_app(app, pilot)

    asyncio.run(main())


@pytest.mark.parametrize("size,visible", [((80, 24), 13), ((100, 30), 13), ((60, 20), 9)])
def test_home_options_are_all_reachable_without_scrolling(tmp_path, size, visible):
    async def journey(app, pilot):
        choices = app.query_one(OptionList)
        assert choices.size.height >= min(visible, choices.option_count)  # 80x24: every Home option at once.
        assert choices.region.bottom <= app.size.height
        assert not app.has_class("toosmall")

    run(tmp_path, size, journey)


@pytest.mark.parametrize("size", [(80, 24), (100, 30), (60, 20)])
def test_add_exam_form_buttons_stay_on_screen(tmp_path, size):
    async def journey(app, pilot):
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Add exam")
        submit, back = app.query_one("#submit", Button), app.query_one("#back", Button)
        await wait_for(pilot, lambda: submit.region.height and back.region.height, "the form buttons to be laid out")
        assert submit.region.height and submit.region.bottom <= app.size.height
        assert back.region.bottom <= app.size.height
        assert app.query_one("#title", Input).region.y >= 4
        await pilot.press("escape")
        await wait_prompt(app, pilot, home=True)

    run(tmp_path, size, journey)


def test_too_small_window_asks_to_enlarge_instead_of_clipping(tmp_path):
    async def journey(app, pilot):
        await pilot.resize_terminal(40, 12)
        await wait_for(pilot, lambda: app.has_class("toosmall"), "the too-small notice")
        await settle(pilot)
        assert app.has_class("toosmall")
        notice = str(app.query_one("#toosmall", Static).render())
        assert "enlarge the window" in notice and "now 40 by 12" in notice
        assert app.query_one("#body").region.height == 0 or not app.query_one("#body").display
        await pilot.resize_terminal(80, 24)
        await wait_for(pilot, lambda: not app.has_class("toosmall"), "the notice to go away")
        assert not app.has_class("toosmall")

    run(tmp_path, (80, 24), journey)


def test_resize_keeps_the_scroll_offset_of_the_log(tmp_path):
    async def journey(app, pilot):
        for number in range(80):
            app.output_lines.append(f"line {number}")
            app.query_one("#activity", RichLog).write(f"line {number}")
        log = app.query_one("#activity", RichLog)
        # Each write queues a scroll to the end; let the last one land before scrolling up by hand.
        await wait_for(
            pilot,
            lambda: len(log.lines) >= 80 and log.max_scroll_y > 30 and log.scroll_y == log.max_scroll_y,
            "the log lines to be laid out and scrolled to the end",
        )
        await settle(pilot)
        log.scroll_to(y=3, animate=False)
        await settle(pilot)
        assert log.scroll_y == 3
        await pilot.resize_terminal(85, 24)
        await wait_for(pilot, lambda: app.size.width == 85, "the resized terminal")
        await settle(pilot)
        assert log.scroll_y <= 10  # It did not jump to the bottom (67+).

    run(tmp_path, (80, 24), journey)


def test_search_box_is_hidden_when_short_and_escape_clears_it_first(tmp_path):
    async def journey(app, pilot):
        assert not app.query_one("#filter", Input).display
        await pilot.press("ctrl+f")
        assert app.query_one("#filter", Input).display and app.focused is app.query_one("#filter", Input)
        await pilot.press(*"Sync")
        assert app.query_one(OptionList).option_count == 1
        await pilot.press("escape")  # Clears the search; the question stays open.
        await pilot.pause()
        assert app.query_one("#filter", Input).value == "" and app.query_one(OptionList).option_count > 5
        assert app.active_request and app.active_request.prompt.home

    run(tmp_path, (80, 24), journey)


def test_enter_on_last_field_and_ctrl_s_submit_the_form(tmp_path):
    async def journey(app, pilot):
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Add exam")
        app.query_one("#title", Input).value = "Exam by Enter"
        app.query_one("#day", Input).value = "2026-12-18"
        app.query_one("#reminder", Input).focus()
        await pilot.press("enter")  # Enter on the last field saves.
        await wait_prompt(app, pilot, home=True)
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Add exam")
        app.query_one("#title", Input).value = "Exam by Ctrl+S"
        await pilot.press("ctrl+s")
        await wait_prompt(app, pilot, home=True)
        assert any("Exam by Ctrl+S" in line for line in app.output_lines)

    run(tmp_path, (100, 38), journey)


def test_checkboxes_show_a_text_marker(tmp_path):
    async def journey(app, pilot):
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Add exam")
        box = app.query_one("#important", Checkbox)
        assert str(box.label).startswith("[ ] Important")
        box.value = True
        await pilot.pause()
        assert str(box.label).startswith("[x] Important")
        await pilot.press("escape")
        await pilot.press("escape")
        await wait_prompt(app, pilot, home=True)

    run(tmp_path, (100, 38), journey)


def test_file_picker_starts_in_a_sensible_folder_and_filters_candidates(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "Downloads").mkdir(parents=True)
    (home / ".cache").mkdir()
    (home / "Downloads" / "syl.pdf").write_bytes(b"%PDF")
    (home / "Downloads" / "notes.docx").write_bytes(b"x")
    (home / "Downloads" / ".hidden.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: home)

    async def main():
        from textual.app import App

        class Host(App):
            def on_mount(self):
                self.push_screen(FilePicker(""))

        app = Host()
        async with app.run_test(size=(100, 36)) as pilot:
            await wait_for(pilot, lambda: isinstance(app.screen, FilePicker), "the file picker")
            picker = app.screen
            assert isinstance(picker, FilePicker) and picker.folder == home / "Downloads"
            tree = picker.query_one(CandidateTree)
            await wait_for(pilot, lambda: bool(tree.root.children), "the folder to load")
            names = sorted(p.name for p in tree.filter_paths([*(home / "Downloads").iterdir(), home / ".cache"]))
            assert names == ["syl.pdf"]

    asyncio.run(main())
