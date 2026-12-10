"""Function-size budget for the whole package and the per-prompt context cache (#125)."""

import ast
from contextlib import closing
from pathlib import Path
from typing import cast

import pytest

from syllabus_app.application import add_manual
from syllabus_app.domain import Course
from syllabus_app.store import Store
from syllabus_app.tui import CalendarApp, Context, InteractiveTerminal

PACKAGE = Path(__file__).parent.parent / "syllabus_app"
# Statements per function (nested ones included), so the limit does not move when the formatter rewraps lines.
# Split a bigger function by stage instead of raising this.
BUDGET = 40
MODULES = sorted(path.name for path in PACKAGE.glob("*.py"))
# Functions allowed to exceed the budget, each with the reason. Empty: every function fits.
ALLOWED_LONG: dict[tuple[str, str], str] = {}


def function_sizes(name: str) -> dict[str, int]:
    tree = ast.parse((PACKAGE / name).read_text(encoding="utf-8"))
    return {
        node.name: sum(isinstance(child, ast.stmt) for child in ast.walk(node)) - 1
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


@pytest.mark.parametrize("name", MODULES)
def test_no_function_exceeds_the_length_budget(name):
    long = [(fn, size) for fn, size in function_sizes(name).items() if size > BUDGET and (name, fn) not in ALLOWED_LONG]
    assert not long, f"{name}: split these by stage (budget {BUDGET} statements): {long}"


def test_the_long_function_allowlist_has_no_stale_entries():
    stale = [key for key in ALLOWED_LONG if function_sizes(key[0]).get(key[1], 0) <= BUDGET]
    assert not stale, f"These now fit the budget; remove them from ALLOWED_LONG: {stale}"


class FakeApp:
    simulate = True

    def __init__(self):
        self.messages = []

    def post_message(self, message):
        self.messages.append(message)


@pytest.fixture
def terminal(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        app = FakeApp()
        yield InteractiveTerminal(store, app=cast(CalendarApp, app), write=lambda _: None), store, course, app


def test_context_is_not_recomputed_for_every_prompt_but_follows_every_change(terminal, monkeypatch):
    ui, store, course, app = terminal
    loads = []
    original = store.items
    monkeypatch.setattr(store, "items", lambda *args, **kwargs: loads.append(1) or original(*args, **kwargs))
    for _ in range(25):  # a long form asks many prompts; each one refreshes the sidebar
        ui.context()
    assert len(loads) == 1 and len(app.messages) == 25
    assert all(isinstance(m, Context) for m in app.messages)
    assert "0 confirmed" in app.messages[-1].sidebar
    add_manual(store, course, "Report", "2026-12-09", reviewed=True)
    ui.context()
    assert len(loads) == 2 and "1 confirmed" in app.messages[-1].sidebar and "1 ready" in app.messages[-1].status


def test_context_sees_changes_made_by_another_window(terminal, tmp_path):
    ui, store, course, app = terminal
    ui.context()
    assert "0 confirmed" in app.messages[-1].sidebar
    with closing(Store(tmp_path / "work.sqlite3")) as other:
        add_manual(other, course, "Report", "2026-12-09", reviewed=True)
    ui.context()
    assert "1 confirmed" in app.messages[-1].sidebar
