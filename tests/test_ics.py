"""ICS export safety and fidelity."""

from contextlib import closing
from datetime import UTC, datetime
import random

import pytest

from plain import Pick, run_plain
from syllabus_app.application import add_manual
from syllabus_app.domain import Course
from syllabus_app.ics import build_calendar, course_counts, escape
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
        add_manual(
            store,
            course,
            f"Event {index}{noise}x",
            "2026-12-10",
            "09:00",
            "10:00",
            tags=(f"tag{noise}",),
            reviewed=True,
        )
    exported = build_calendar(store, NOW)
    assert exported.count == 300 and not exported.skipped
    assert only_htab_controls(exported.content) and "‮" not in exported.content


def two_course_workspace(store, course):
    other = Course.create("OTHER", "Fall", 2026, "Europe/London")
    store.add_course(other)
    mine = add_manual(store, course, "Exam", "2026-06-15", "10:00", "11:00", "exam", reviewed=True)
    summer = add_manual(store, course, "Assignment", "2026-12-15", reviewed=True)
    theirs = add_manual(store, other, "Lecture", "2026-03-30", "09:00", "10:00", "meeting", reviewed=True)
    return other, mine, summer, theirs


def test_timed_events_keep_their_zone_opaque_and_relative_alarms(workspace):
    store, course = workspace
    two_course_workspace(store, course)
    text = build_calendar(store, NOW).content.replace("\r\n ", "")
    assert (
        "DTSTART;TZID=America/New_York:20260615T100000" in text and "DTSTART;TZID=Europe/London:20260330T090000" in text
    )
    assert text.count("TRANSP:OPAQUE") == 2 and text.count("TRANSP:TRANSPARENT") == 1  # The all-day item is free.
    assert "TRIGGER:-PT1440M" in text and "TRIGGER:-PT15M" in text and "TRIGGER:-PT900M" in text
    assert "VALUE=DATE-TIME" not in text
    assert "TZID:America/New_York" in text and "TZID:Europe/London" in text and text.count("BEGIN:VTIMEZONE") == 2
    assert "X-WR-CALNAME:Syllabus Calendar" in text


def test_course_selection_filters_events_and_names_a_single_course_calendar(workspace):
    store, course = workspace
    other, *_ = two_course_workspace(store, course)
    counts = {c.name: n for c, n in course_counts(store)}
    assert counts == {"DEMO": 2, "OTHER": 1}
    only = build_calendar(store, NOW, {other.id})
    assert only.count == 1 and "X-WR-CALNAME:OTHER" in only.content and "Exam" not in only.content
    assert "America/New_York" not in only.content
    assert build_calendar(store, NOW).count == 3


def test_plain_export_shows_per_course_counts_and_exports_the_chosen_course(workspace, tmp_path):
    store, course = workspace
    other, *_ = two_course_workspace(store, course)
    target = tmp_path / "other.ics"
    # Export ICS > pick the second course > path > confirm the write.
    transcript = run_plain(store, [Pick("Export ICS"), "3", str(target), "yes", Pick("Quit")])
    assert "All courses (3 events)" in transcript and "DEMO — Fall 2026 (2 events)" in transcript
    assert "OTHER — Fall 2026 (1 events)" in transcript
    text = target.read_text(encoding="utf-8")
    assert "X-WR-CALNAME:OTHER" in text and text.count("BEGIN:VEVENT") == 1
    everything = tmp_path / "all.ics"
    run_plain(store, [Pick("Export ICS"), "1", str(everything), "yes", Pick("Quit")])
    assert everything.read_text(encoding="utf-8").count("BEGIN:VEVENT") == 3
    skipped = tmp_path / "skipped.ics"
    run_plain(store, [Pick("Export ICS"), "1", str(skipped), "no", Pick("Quit")])
    assert not skipped.exists()
    run_plain(
        store, [Pick("Export ICS"), "1", str(skipped), "", Pick("Quit")]
    )  # Enter at "Write file" performs the chosen export.
    assert skipped.exists()


def test_single_course_export_does_not_ask_which_course(workspace, tmp_path):
    store, course = workspace
    add_manual(store, course, "Exam", "2026-06-15", "10:00", "11:00", "exam", reviewed=True)
    target = tmp_path / "one.ics"
    transcript = run_plain(store, [Pick("Export ICS"), str(target), "yes", Pick("Quit")])
    assert "Courses to export" not in transcript and target.exists()


def test_vtimezone_covers_daylight_saving_changes_around_the_events(workspace):
    store, course = workspace
    add_manual(store, course, "Exam", "2026-06-15", "10:00", "11:00", "exam", reviewed=True)
    text = build_calendar(store, NOW).content
    zone_block = text[text.index("BEGIN:VTIMEZONE") : text.index("END:VTIMEZONE")]
    assert "TZOFFSETFROM:-0500\r\nTZOFFSETTO:-0400" in zone_block and "BEGIN:DAYLIGHT" in zone_block
    assert "TZOFFSETFROM:-0400\r\nTZOFFSETTO:-0500" in zone_block and "TZNAME:EDT" in zone_block
    assert "DTSTART:20260308T020000" in zone_block and "DTSTART:20261101T020000" in zone_block
