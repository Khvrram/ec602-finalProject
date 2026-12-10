"""ICS export safety and fidelity."""

from contextlib import closing
from datetime import UTC, datetime
import random

import pytest

from syllabus_app.application import add_manual
from syllabus_app.domain import Course
from syllabus_app.ics import build_calendar, escape
from syllabus_app.store import Store

NOW = datetime(2026, 12, 1, tzinfo=UTC)


@pytest.fixture
def workspace(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        yield store, course


def only_htab_controls(text: str) -> bool:
    return not any((ord(c) < 32 or 127 <= ord(c) < 160) and c not in "\t" for c in text.replace("\r\n", ""))


def test_escape_strips_every_control_and_bidi_character():
    fuzz = "".join(chr(c) for c in range(0, 0xA0)) + "‮⁦‏ end;with,commas\\"
    escaped = escape(fuzz)
    assert only_htab_controls(escaped) and "‮" not in escaped
    assert "\\;" in escaped and "\\," in escaped and "\\\\" in escaped


def test_control_character_fuzz_of_three_hundred_events_exports_no_control_bytes(workspace):
    store, course = workspace
    rng = random.Random(84)
    junk = [chr(c) for c in (*range(0, 32), *range(127, 160), 0x202E, 0x2066, 0x200F)]
    for index in range(300):
        noise = "".join(rng.choice(junk) for _ in range(6))
        add_manual(store, course, f"Event {index}{noise}x", "2026-12-10", "09:00", "10:00",
                   tags=(f"tag{noise}",), reviewed=True)
    exported = build_calendar(store, NOW)
    assert exported.count == 300 and not exported.skipped
    assert only_htab_controls(exported.content) and "‮" not in exported.content
