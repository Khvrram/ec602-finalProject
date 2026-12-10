"""Core hygiene: strict ids, source numbering, shared limits and no runtime asserts."""

from contextlib import closing
import ast
from pathlib import Path

import pytest

from syllabus_app.application import add_manual, import_text, save_correction
from syllabus_app.domain import Course, check_id, new_id, revise
from syllabus_app.store import Store

PACKAGE = Path(__file__).parent.parent / "syllabus_app"
CORE = ["domain.py", "store.py", "application.py", "ics.py", "simulation.py", "terminal.py", "meeting_review.py"]


@pytest.mark.parametrize("value", [
    "{12345678-1234-5678-1234-567812345678}", "12345678-1234-5678-1234-567812345678",
    "urn:uuid:12345678-1234-5678-1234-567812345678", new_id().upper(), "", "xyz", " " + new_id(),
])
def test_only_canonical_lowercase_hex_ids_are_accepted(value):
    with pytest.raises(ValueError, match="Invalid local identity"):
        check_id(value)


def test_generated_ids_pass():
    check_id(new_id())


def test_imported_sources_are_numbered_without_manual_entries_and_corrections(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "UTC")
        store.add_course(course)
        for index in range(6):
            item = add_manual(store, course, f"Manual {index}", "2026-12-15", reviewed=True)
        save_correction(store, item, revise(item, title="Changed"))
        first = import_text(store, course, "Quiz 1 due Oct 5, 2026", "syl.txt")
        second = import_text(store, course, "Quiz 2 due Oct 6, 2026", "syl2.txt")
        assert (first.version, second.version) == (1, 2)
        assert [s.version for s in store.imported_sources(course.id)] == [1, 2]


ALL_MODULES = sorted(path.name for path in PACKAGE.glob("*.py"))
LIMITS = (40320, 371, 2500, "2500")  # each is defined once, as a module constant, in its home module
HOMES = {"domain.py": (40320, 371), "google.py": (2500,)}
# tui.py still asserts and repeats 40320 until the UI stream lands (#99); drop it from this set then.
UI_PENDING = {"tui.py"}


def _tree(name: str) -> ast.Module:
    return ast.parse((PACKAGE / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", [n for n in ALL_MODULES if n not in UI_PENDING])
def test_runtime_invariants_are_not_asserts(name):
    assert not [n for n in ast.walk(_tree(name)) if isinstance(n, ast.Assert)], f"{name} uses assert"


@pytest.mark.parametrize("name", [n for n in ALL_MODULES if n not in UI_PENDING])
def test_limits_are_defined_once_and_imported_elsewhere(name):
    tree = _tree(name)
    home = HOMES.get(name, ())
    definitions = {id(top.value) for top in tree.body if isinstance(top, ast.Assign)}
    literals = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and n.value in LIMITS
                and not (n.value in home and id(n) in definitions)]
    assert not literals, f"{name} repeats a limit {literals}; use the named constants"


def test_importing_the_application_module_does_not_load_the_ocr_error_classes_eagerly():
    tree = ast.parse((PACKAGE / "application.py").read_text(encoding="utf-8"))
    eager = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))
             and "rapidocr" in ast.unparse(n)]
    assert not eager
