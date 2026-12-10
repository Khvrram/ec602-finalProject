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


def test_core_modules_use_shared_limits_and_no_runtime_asserts():
    for name in CORE:
        tree = ast.parse((PACKAGE / name).read_text(encoding="utf-8"))
        assert not [n for n in ast.walk(tree) if isinstance(n, ast.Assert)], f"{name} uses assert"
        if name != "domain.py":
            literals = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and n.value in (40320, 371)]
            assert not literals, f"{name} repeats a limit; use the constants in domain.py"


def test_importing_the_application_module_does_not_load_the_ocr_error_classes_eagerly():
    tree = ast.parse((PACKAGE / "application.py").read_text(encoding="utf-8"))
    eager = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))
             and "rapidocr" in ast.unparse(n)]
    assert not eager
