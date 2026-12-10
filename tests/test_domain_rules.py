"""Domain rules: reminders, zones, sanitising, evidence selection, identities."""

from contextlib import closing
import json
import re
from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from plain import Pick, run_plain
from syllabus_app.application import add_manual, confirm_item, import_text, save_correction, weekly_view
from syllabus_app.domain import (
    Course,
    DatedSession,
    Evidence,
    Source,
    WorkItem,
    canonical_zone,
    confirm,
    day_start,
    event_payload,
    new_id,
    revise,
)
from syllabus_app.ics import build_calendar, export_calendar
from syllabus_app.store import Store
from syllabus_app.terminal import Terminal


@pytest.fixture
def workspace(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        yield store, course


def minutes(payload):
    return [r["minutes"] for r in payload["reminders"]["overrides"]]


def test_class_meetings_default_to_fifteen_minutes_regardless_of_the_course_default(workspace):
    store, course = workspace
    item = add_manual(store, course, "Lecture", "2026-09-03", "16:00", "17:00", "meeting", reviewed=True)
    assert minutes(event_payload(item, course)) == [15]
    quiet = replace(course, timed_reminder_minutes=-1)
    assert minutes(event_payload(item, quiet)) == [15]
    assert minutes(event_payload(item, replace(course, timed_reminder_minutes=60))) == [15]
    exam = add_manual(store, course, "Exam", "2026-09-03", "16:00", "17:00", "exam", reviewed=True)
    assert minutes(event_payload(exam, course)) == [1440]


def test_class_reminder_can_be_explicitly_changed_or_turned_off(workspace):
    store, course = workspace
    item = add_manual(
        store, course, "Lecture", "2026-09-03", "16:00", "17:00", "meeting", reviewed=True, reminder_minutes=45
    )
    assert minutes(event_payload(item, course)) == [45]
    off = add_manual(
        store, course, "Lecture 2", "2026-09-04", "16:00", "17:00", "meeting", reviewed=True, reminder_minutes=-1
    )
    assert minutes(event_payload(off, course)) == []


def test_terminal_shows_the_real_class_default_reminder(workspace):
    store, course = workspace
    item = add_manual(store, course, "Lecture", "2026-09-03", "16:00", "17:00", "meeting", reviewed=True)
    output = []
    Terminal(store, None, read=lambda prompt: "", write=output.append).show(item)
    assert "15 minutes before (course default)" in "\n".join(output)


@pytest.mark.parametrize(
    "zone_name,day",
    [
        ("America/Santiago", "2026-09-06"),
        ("Asia/Beirut", "2027-03-28"),
        ("Africa/Cairo", "2026-04-24"),
        ("America/Asuncion", "2026-10-04"),
        ("Atlantic/Azores", "2026-03-29"),
        ("Atlantic/Azores", "2026-10-25"),
    ],
)
def test_all_day_work_confirms_appears_in_its_week_and_exports_in_midnight_gap_zones(workspace, zone_name, day):
    store, course = workspace
    local = replace(course, timezone=zone_name)
    store.update_course(local, course)
    item = add_manual(store, local, "Essay", day, reviewed=True)
    assert item.review_status == "confirmed"
    reminder = event_payload(item, local)["reminders"]["overrides"]
    assert len(reminder) == 1 and 0 <= reminder[0]["minutes"] <= 40320
    selected = date.fromisoformat(day)
    view = weekly_view(store, datetime(2026, 1, 1, tzinfo=UTC), zone_name, selected)
    assert item.id in {i.id for i in view.week} and not view.needs_dates
    content, count = export_calendar(store, datetime(2026, 1, 1, tzinfo=UTC))
    assert count == 1 and "SUMMARY:[DEMO] Essay" in content


def test_day_start_is_the_first_valid_instant_of_the_civil_day():
    santiago = day_start("2026-09-06", "America/Santiago")
    assert (santiago.hour, santiago.minute) == (1, 0)
    assert day_start("2026-09-05", "America/Santiago").hour == 0
    assert day_start("2026-12-10", "UTC").isoformat() == "2026-12-10T00:00:00+00:00"


def test_confirm_rejects_an_all_day_reminder_the_selected_calendar_cannot_represent(workspace):
    store, course = workspace
    draft = add_manual(store, course, "Midnight", "2026-12-10", reminder_minutes=0)
    # NY day starts five hours after UTC midnight, so a 0-minute reminder lands before it.
    assert confirm(draft, course).review_status == "confirmed"
    with pytest.raises(ValueError, match="0–40320"):
        confirm(draft, course, "Pacific/Auckland")
    store.set_setting(
        "target",
        {
            "service": "simulation",
            "account": "a",
            "calendar_id": "a.b",
            "name": "n",
            "writable": True,
            "timezone": "Pacific/Auckland",
        },
    )
    with pytest.raises(ValueError, match="0–40320"):
        confirm_item(store, draft, course)
    with pytest.raises(ValueError, match="0–40320"):
        add_manual(store, course, "Midnight 2", "2026-12-11", reminder_minutes=0, reviewed=True)


HOSTILE = '\x1b[2J\x1b]0;pwned\x07 ‮evil‬ <a href="https://evil.example/login">Click to re-authorize</a> & more'


def test_text_is_stored_normalised_without_controls_bidi_or_escape_residue():
    course_id = new_id()
    item = WorkItem(new_id(), course_id, "  spaced \x1b[31m   red\x00 ", tags=("ok\x1b[2J", "a\nb"))
    assert item.title == "spaced red" and item.tags == ("ok", "a b")
    evidence = Evidence(new_id(), None, "line\x07 one‮\n\ttwo", inference="x\x00y")
    assert (evidence.context, evidence.inference) == ("line one two", "xy")
    session = DatedSession("2026-09-03", "Intro\x07 to\x1b[31m shell \x00", None, None, evidence)
    assert session.title == "Intro to shell"
    assert Course.create("A\x07B", "Fa\x1bll", 2026, "UTC").name == "AB"
    assert Source(new_id(), course_id, "0" * 64, "syl\x07.pdf", 1, ()).name == "syl.pdf"


def test_hostile_pasted_text_cannot_become_live_markup_or_terminal_control(workspace):
    store, course = workspace
    import_text(store, course, f"{HOSTILE}\nQuiz 1 due Oct 5, 2026 {HOSTILE}")
    candidate = next(c for c in store.candidates(course.id) if c.day)
    assert all(ord(ch) >= 32 or ch == "\n" for e in candidate.evidence for ch in e.context)
    item = confirm(candidate, course)
    # Whatever extraction keeps, markup in evidence must be shown as text, never sent as HTML.
    item = replace(item, evidence=(Evidence(item.evidence[0].source_id, 1, "Quiz 1 " + HOSTILE),))
    payload = event_payload(item, course)
    description = payload["description"]
    assert "<a " not in description and "&lt;a href" in description
    assert not any(ord(ch) < 32 and ch != "\n" for ch in description + payload["summary"])
    assert not any(ch in description for ch in "‮‬")
    output = []
    Terminal(store, None, read=lambda prompt: "", write=output.append).show_event(payload)
    shown = "\n".join(line.removeprefix("    ") for line in output)  # the preview indents every line the same way
    assert description in shown, "The preview shows exactly the outgoing text"


def test_lone_surrogate_text_imports_after_scrubbing(workspace):
    store, course = workspace
    source = import_text(store, course, "Quiz 1 due Oct 5, 2026 \ud83d end")
    assert source.version >= 1
    assert any(c.day == "2026-10-05" for c in store.candidates(course.id))


@pytest.mark.parametrize(
    "name",
    [
        "Europe/london",
        "est",
        "utc",
        "US/Eastern",
        "EST5EDT",
        "Etc/GMT+5",
        "EST",
        "GMT",
        "Zulu",
        "america/new_york",
        "New_York",
        "",
        "../etc/passwd",
    ],
)
def test_only_canonical_area_city_zone_names_are_accepted(name):
    with pytest.raises(ValueError, match="Area/City"):
        canonical_zone(name)
    with pytest.raises(ValueError, match="Area/City"):
        Course.create("X", "Fall", 2026, name)


@pytest.mark.parametrize(
    "name", ["America/New_York", "Europe/London", "UTC", "Asia/Kolkata", "America/Argentina/Buenos_Aires"]
)
def test_canonical_zone_names_still_work(name):
    assert canonical_zone(name).key == name
    assert Course.create("X", "Fall", 2026, name).timezone == name


def test_the_error_suggests_the_right_spelling():
    with pytest.raises(ValueError, match="Europe/London"):
        canonical_zone("europe/london")


def test_a_stored_course_with_an_unknown_zone_is_not_trusted_on_load(workspace):
    store, course = workspace
    data = json.loads(store.db.execute("SELECT data FROM courses WHERE id=?", (course.id,)).fetchone()[0])
    data["timezone"] = "Mars/Olympus"
    with store.db:
        store.db.execute("UPDATE courses SET data=? WHERE id=?", (json.dumps(data), course.id))
    assert store.courses() == [] and len(store.unreadable) == 1


def test_create_course_prompt_reprompts_a_legacy_zone_and_enter_keeps_the_default(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        # Courses > Create; name, term (Enter), year, bad zone, then Enter for the default zone; save.
        transcript = run_plain(
            store, [Pick("Courses"), Pick("Create course"), "PHYS 101", "", "2026", "est", "", "yes", Pick("Quit")]
        )
        assert "Area/City" in transcript
        assert [c.timezone for c in store.courses()] == ["America/New_York"]


def corrected_many_times(store, course, count=6):
    import_text(store, course, "Midterm 1 is on October 20, 2026 at 15:00.", "Syllabus.txt")
    item = confirm(store.candidates(course.id)[0], course)
    store.decide_candidate(store.candidates(course.id)[0], replace(item, revision=1, review_status="draft"))
    item = store.items(course.id)[0]
    for version in range(count):
        item = save_correction(store, item, revise(item, title=f"Midterm 1 v{version}"))
    return item


def test_description_keeps_the_original_evidence_after_many_corrections(workspace):
    store, course = workspace
    item = corrected_many_times(store, course)
    final = confirm(item, course)
    description = event_payload(final, course, source_names=store.source_names(final))["description"]
    lines = description.split("\n")
    evidence = [line for line in lines if "Midterm 1 is on" in line or "User supplied" in line]
    assert any(line.startswith("Syllabus.txt p.1: ") and "October 20, 2026" in line for line in evidence)
    assert sum("User supplied" in line for line in evidence) == 1, "repeated corrections collapse to the latest"
    assert "v5" in description
    assert len(evidence) <= 3 and len(description) < 1200


def test_description_lines_have_no_source_ids_placeholders_or_trailing_space(workspace):
    store, course = workspace
    manual = add_manual(store, course, "Essay", "2026-12-17", reviewed=True)
    synced = corrected_many_times(store, course, 1)
    for item in (manual, confirm(synced, course)):
        description = event_payload(item, course, source_names=store.source_names(item))["description"]
        assert not re.search(r"[0-9a-f]{32}", description) and "page -" not in description
        assert all(line == line.rstrip() for line in description.split("\n"))
    unnamed = event_payload(confirm(synced, course), course)["description"]
    assert not re.search(r"[0-9a-f]{32}", unnamed)


def test_weekly_view_keeps_an_item_whose_time_cannot_be_built_and_reports_it(workspace):
    store, course = workspace
    gap = WorkItem(
        new_id(),
        course.id,
        "Spring forward",
        day="2026-03-08",
        start="02:30",
        all_day=False,
        date_status="resolved",
        review_status="confirmed",
    )
    store.save_item(gap)
    view = weekly_view(store, datetime(2026, 3, 9, tzinfo=UTC), "America/New_York", date(2026, 3, 8))
    assert gap.id in {i.id for i in view.week} and not view.needs_dates
    assert any("Spring forward" in warning for warning in view.warnings)
    good = add_manual(store, course, "Fine", "2026-03-09", reviewed=True)
    exported = build_calendar(store, datetime(2026, 3, 9, tzinfo=UTC))
    assert exported.count == 1 and "Fine" in exported.content and len(exported.skipped) == 1
    assert "Spring forward" in exported.skipped[0] and good.id in exported.content
