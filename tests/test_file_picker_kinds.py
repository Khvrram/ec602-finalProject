"""Browse lists the files the current prompt asks for: syllabi for import, the JSON for Google sign-in."""

import asyncio
from pathlib import Path

from textual.widgets import Button, Input, Static

import syllabus_app.terminal as module
from syllabus_app.tui import CalendarApp
from syllabus_app.tui_widgets import CandidateTree, FilePicker
from test_tui import choose, escape_to_home, quit_app, wait_for, wait_prompt, workspace


def files_in(folder: Path, names: list[str]) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_text("{}", encoding="utf-8")
    return sorted(folder.iterdir())


def test_sign_in_browse_lists_and_uses_the_credentials_json(tmp_path, monkeypatch):
    workspace(tmp_path)
    credentials = tmp_path / "credentials"
    files_in(credentials, ["google-desktop-windows.json", "syllabus.pdf", "notes.txt"])
    client = credentials / "google-desktop-windows.json"
    monkeypatch.setattr(module, "default_client_path", lambda: client)

    async def journey():
        app = CalendarApp(tmp_path)
        async with app.run_test(size=(100, 36)) as pilot:
            await wait_prompt(app, pilot, home=True)
            await choose(app, pilot, "Google Calendar")
            await wait_prompt(app, pilot, "Google Calendar")
            await choose(app, pilot, "Sign in or reconnect")
            await wait_prompt(app, pilot, "credentials JSON")
            assert await pilot.click("#browse")
            await wait_for(
                pilot,
                lambda: isinstance(app.screen, FilePicker) and bool(app.screen.query_one(CandidateTree).root.children),
                "the file picker to list the credentials folder",
            )
            picker = app.screen
            assert isinstance(picker, FilePicker) and picker.folder == credentials
            shown = [node.data.path.name for node in picker.query_one(CandidateTree).root.children]
            assert shown == ["google-desktop-windows.json"], shown
            hint = str(picker.query(Static)[1].render())
            assert "JSON" in hint and "PDF" not in hint
            await pilot.press("down", "enter")
            await pilot.pause()
            assert picker.query_one("#use-file", Button).disabled is False
            assert await pilot.click("#use-file")
            await pilot.pause()
            assert app.query_one("#answer", Input).value == str(client)
            await escape_to_home(app, pilot)
            await quit_app(app, pilot)

    asyncio.run(journey())


def test_syllabus_browse_still_hides_json_and_lists_every_importable_type(tmp_path):
    folder = tmp_path / "inputs"
    paths = files_in(folder, ["a.pdf", "b.txt", "c.md", "d.markdown", "e.text", "client.json", "f.docx"])

    async def main():
        from textual.app import App

        class Host(App):
            def on_mount(self):
                self.push_screen(FilePicker(str(folder / "a.pdf")))

        app = Host()
        async with app.run_test(size=(100, 36)) as pilot:
            await wait_for(pilot, lambda: isinstance(app.screen, FilePicker), "the file picker")
            tree = app.screen.query_one(CandidateTree)
            names = sorted(p.name for p in tree.filter_paths(paths))
            assert names == ["a.pdf", "b.txt", "c.md", "d.markdown", "e.text"]

    asyncio.run(main())
