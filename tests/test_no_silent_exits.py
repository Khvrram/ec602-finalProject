"""Every Back / keep / cancel / decline path says what happened, in both interfaces (#161, owner's #74 complaint).

A transcript must never look the same for "done" and "not done". The AST test below fails when someone adds a
branch that only returns; the behaviour tests drive the choices that used to leave without a word.
"""

import ast
from contextlib import closing
from pathlib import Path

import pytest

import syllabus_app
from plain import Pick, run_plain
from syllabus_app.application import add_manual, import_text
from syllabus_app.domain import Course
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from test_tui import choose, wait_prompt, workspace
from test_tui_actions import drive, open_store, said

PACKAGE = Path(syllabus_app.__file__).parent
SOURCES = ("terminal.py", "tui.py", "meeting_review.py")
# Calls that always say what happened (or ask and acknowledge a "no") before a branch may simply return.
SAYS = {"proceed", "confirm_not_duplicate", "confirm_restore"}
# (function, condition) -> why returning without a line of its own is fine.
ALLOWED = {
    ("proceed", "self.decide(prompt, action, cancel, default)"): "returns True; the decline path says it",
    ("main_loop", "choice == len(actions)"): "Quit; the session says goodbye",
    ("course_saved_message", "not demoted"): "returns text",
    ("confirm_not_duplicate", "same is None"): "returns True",
    ("status_text", "item.review_status == 'removed'"): "returns text",
    ("status_text", "not item.day or item.date_status == 'needs_date'"): "returns text",
    ("edit_menu", "change is None"): "every change_* step says why before returning None",
    ("confirm_restore", "item.kind != 'meeting'"): "returns True",
    ("confirm_restore", "not same_day"): "returns True",
    ("connections", "finished"): "the connection action already printed its result",
    ("course_time", "not item or not course or (not item.day)"): "returns text",
    ("verify_calendar", "not hasattr(self.provider, 'app_events')"): "nothing to check; no action was taken",
    ("approve_preview", "answer == 'yes'"): "returns True",
    ("reflow_output", "not isinstance(log, RichLog)"): "layout helper",
    ("reply", "self.active_request is not request or request.ready.is_set()"): "late click on a closed prompt",
    ("generate_sessions", "expanded is None"): "expand_skipping already said class review stopped",
}


def silent_returns() -> list[str]:
    found = []
    for name in SOURCES:
        tree = ast.parse((PACKAGE / name).read_text(encoding="utf-8"))
        for function in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
            for node in (n for n in ast.walk(function) if isinstance(n, ast.If)):
                condition = ast.unparse(node.test)
                says = any(
                    isinstance(call.func, ast.Attribute) and call.func.attr in SAYS
                    for call in ast.walk(node.test)
                    if isinstance(call, ast.Call)
                )
                for branch in (node.body, node.orelse):
                    bare = (
                        len(branch) == 1
                        and isinstance(branch[0], ast.Return)
                        and (branch[0].value is None or ast.unparse(branch[0].value) == "None")
                    )
                    if bare and not says and (function.name, condition) not in ALLOWED:
                        found.append(f"{name}:{node.lineno} {function.name}: if {condition}: {ast.unparse(branch[0])}")
    return found


def test_no_branch_returns_without_saying_what_happened():
    found = silent_returns()
    assert not found, (
        "These branches leave a menu or action without telling the student what happened. Say it (for example "
        "'Kept - nothing was removed.') or add the branch to ALLOWED with a reason:\n" + "\n".join(found)
    )


def test_allowlist_has_no_stale_entries():
    live = set()
    for name in SOURCES:
        tree = ast.parse((PACKAGE / name).read_text(encoding="utf-8"))
        for function in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
            live |= {(function.name, ast.unparse(n.test)) for n in ast.walk(function) if isinstance(n, ast.If)}
    assert not set(ALLOWED) - live


@pytest.fixture
def ws(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    yield store, course
    store.close()


def test_plain_keep_syllabus_says_it_was_kept(ws):
    store, course = ws
    source = import_text(store, course, "Final exam December 15, 2026", "ec602_syl.pdf")
    out = run_plain(store, [Pick("Courses"), Pick("Syllabi"), Pick("ec602_syl.pdf"), Pick("Back / keep"), Pick("Quit")])
    assert "Kept ec602_syl.pdf — nothing was removed from DEMO." in out
    assert not store.source_removed(source.id)


def test_plain_back_at_menus_says_where_you_are(ws):
    store, _ = ws
    out = run_plain(store, ["/back", Pick("Courses"), "/back", Pick("Quit")])
    assert "You are at the main menu already" in out
    assert "Back at the main menu. Nothing was changed." in out
    assert "Cancelled. Previously saved work is preserved." not in out


def test_plain_declining_the_week_edit_says_nothing_changed(ws):
    store, course = ws
    add_manual(store, course, "Report", "2026-12-09", reviewed=True)
    out = run_plain(store, [Pick("Weekly review"), "", "2026-12-09", "", "n", Pick("Quit")])
    assert "Weekly review finished; nothing was changed." in out


def test_plain_sync_without_a_selected_calendar_says_nothing_was_sent(ws, tmp_path):
    store, _ = ws
    with closing(SimulatedProvider(tmp_path / "remote.sqlite3")) as provider:
        out = run_plain(store, [Pick("Sync"), "", Pick("Disconnect"), Pick("Quit")], provider)
    assert "No calendar was selected, so nothing was sent." in out


def test_tui_keep_syllabus_says_it_was_kept(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        source = import_text(store, course, "Final exam December 15, 2026", "ec602_syl.pdf")

    async def journey(app, pilot):
        await choose(app, pilot, "Syllabi / remove")
        await wait_prompt(app, pilot, "Syllabi for")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Syllabus actions")
        await pilot.press("enter")  # the first choice is Back / keep
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Kept ec602_syl.pdf — nothing was removed from DEMO.")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert not store.source_removed(source.id)


def test_tui_esc_from_a_submenu_says_where_you_are(tmp_path):
    workspace(tmp_path)

    async def journey(app, pilot):
        await choose(app, pilot, "Courses / colors")
        await wait_prompt(app, pilot, "Courses")
        await pilot.press("escape")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Back at the main menu. Nothing was changed.")

    drive(tmp_path, journey)
