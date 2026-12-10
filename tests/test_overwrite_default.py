"""Enter never overwrites a file that is already there (Export ICS), in both interfaces (#162, #163)."""

from plain import Pick, run_plain
from syllabus_app.application import add_manual
from syllabus_app.domain import Course
from syllabus_app.store import Store
from test_tui import choose, fill, wait_prompt, workspace
from test_tui_actions import drive, open_store, said


def test_plain_enter_keeps_an_existing_export_and_a_new_path_still_defaults_to_writing(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    add_manual(store, course, "Report", "2026-12-09", "15:00", reviewed=True)
    target = tmp_path / "calendar.ics"
    try:
        run_plain(store, [Pick("Export ICS"), str(target), "", Pick("Quit")])
        assert "BEGIN:VCALENDAR" in target.read_text(encoding="utf-8")  # a new file: Enter writes it
        target.write_text("MINE", encoding="utf-8")
        out = run_plain(store, [Pick("Export ICS"), str(target), "", Pick("Quit")])
        assert target.read_text(encoding="utf-8") == "MINE"
        assert "Not exported — no file was written or replaced." in out
        run_plain(store, [Pick("Export ICS"), str(target), "yes", Pick("Quit")])
        assert "BEGIN:VCALENDAR" in target.read_text(encoding="utf-8")  # an explicit yes still replaces it
    finally:
        store.close()


def test_tui_enter_keeps_an_existing_export(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        add_manual(store, course, "Report", "2026-12-09", "15:00", reviewed=True)
    target = tmp_path / "calendar.ics"
    target.write_text("MINE", encoding="utf-8")

    async def journey(app, pilot):
        await choose(app, pilot, "Export calendar file")
        await wait_prompt(app, pilot, "Output .ics path")
        await fill(app, pilot, answer=str(target))
        request = await wait_prompt(app, pilot, "Replace existing file")
        assert request.prompt.options == ("Replace file", "Keep existing file") and request.prompt.selected == 1
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Not exported — no file was written or replaced.")

    drive(tmp_path, journey)
    assert target.read_text(encoding="utf-8") == "MINE"
