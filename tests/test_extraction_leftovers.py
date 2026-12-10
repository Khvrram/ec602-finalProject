"""Regression tests for the extraction cases still broken after #131 (issue #40, last comment)."""

from contextlib import closing

import pytest

from syllabus_app.application import import_text
from syllabus_app.dates import find_times
from syllabus_app.domain import Course, Page, new_id
from syllabus_app.extraction import extract
from syllabus_app.meetings import extract_meetings
from syllabus_app.store import Store

HEADER = "Course DEMO 101, Fall 2026\n"
NY = "America/New_York"


def parse(text: str, tz: str | None = NY, year: int = 2026, term: str = "Fall"):
    return extract([Page(text)], new_id(), new_id(), year, term, tz)


def rows(text: str, **kw):
    return [(i.title, i.day, i.start, i.end) for i in parse(text, **kw).items]


def due(clock: str, day: str = "November 19, 2026"):
    item = parse(HEADER + f"Assignment Alpha due {day} at {clock}.").items[0]
    return item


# 1: "17:00 PT", "5pm PT" and "17h00" keep their clock time.
@pytest.mark.parametrize(
    "clock,start",
    [
        ("17:00 PT", "20:00"),
        ("5pm PT", "20:00"),
        ("5 pm PT", "20:00"),
        ("17h00", "17:00"),
        ("09h00", "09:00"),
        ("17:00 PST", "20:00"),
    ],
)
def test_pacific_abbreviation_and_h_notation_keep_the_time(clock, start) -> None:
    item = due(clock)
    assert item.start == start and not item.all_day


def test_points_are_still_not_times() -> None:
    assert find_times("worth 3 pts") == []
    assert find_times("worth 5 PT") == []
    assert [t.start for t in find_times("at 5pm PT")] == ["17:00"]


# 2: zones after a time convert when unambiguous, otherwise the time stays and a warning says so.
@pytest.mark.parametrize(
    "clock,start",
    [
        ("17:00 CET", "11:00"),
        ("17:00 CEST", "10:00"),
        ("17:00 JST", "03:00"),
        ("17:00 Z", "12:00"),
        ("17:00Z", "12:00"),
        ("17:00 America/Los_Angeles", "20:00"),
        ("17:00 Europe/Paris", "11:00"),
        ("17:00 Asia/Kolkata", "06:30"),
        ("17:00 UTC", "12:00"),
    ],
)
def test_unambiguous_zones_convert_with_a_note(clock, start) -> None:
    item = due(clock)
    assert item.start == start
    assert any("converted" in w.lower() for w in item.warnings)


def test_iana_zone_follows_daylight_saving_on_the_stated_date() -> None:
    item = due("17:00 America/Los_Angeles", "July 10, 2026")
    assert item.start == "20:00"
    assert due("17:00 America/Los_Angeles", "March 10, 2026").start == "20:00"  # both sides of the March change
    assert due("17:00 America/Los_Angeles", "March 20, 2026").start == "20:00"


@pytest.mark.parametrize("zone", ["BST", "IST"])
def test_ambiguous_zone_abbreviations_keep_the_time_and_warn(zone) -> None:
    item = due(f"17:00 {zone}")
    assert item.start == "17:00" and item.day == "2026-11-19"
    assert any(zone in w and "ambiguous" in w for w in item.warnings)


def test_unknown_iana_name_warns_instead_of_vanishing() -> None:
    item = due("17:00 America/Foo")
    assert item.start == "17:00" and any("America/Foo" in w for w in item.warnings)


def test_zone_without_a_course_zone_warns() -> None:
    item = parse(HEADER + "Assignment Alpha due November 19, 2026 at 17:00 JST.", tz=None).items[0]
    assert item.start == "17:00" and any("JST" in w for w in item.warnings)


# 3: the hours of a UTC offset are not a second clock time.
@pytest.mark.parametrize("zone", ["UTC+02:00", "GMT+2", "(UTC+2)", "UTC-05:00"])
def test_utc_offset_adds_no_other_time_warning(zone) -> None:
    item = due(f"17:00 {zone}")
    assert not any("Another time" in w for w in item.warnings)
    assert any("converted" in w for w in item.warnings) or item.start == "17:00"


def test_utc_offset_with_comma_form_converts_once() -> None:
    item = parse(HEADER + "Assignment Alpha due November 19, 2026, 17:00 UTC+02:00.").items[0]
    assert item.start == "10:00" and not any("Another time" in w for w in item.warnings)


# 4: date-first table rows that say "due" keep the date cell.
@pytest.mark.parametrize(
    "text",
    [
        "Date | Item\nNov 19, 2026 | Assignment Alpha due\nDec 3, 2026 | Final project due",
        "Date\tItem\nNov 19, 2026\tAssignment Alpha due\nDec 3, 2026\tFinal project due",
        "Date          Item\nNov 19, 2026  Assignment Alpha due\nDec 3, 2026   Final project due",
        "Date | Item\n2026-11-19 | Assignment Alpha due\n2026-12-03 | Final project due",
    ],
)
def test_date_first_rows_containing_due_keep_their_date(text) -> None:
    assert rows(HEADER + text) == [
        ("Assignment Alpha", "2026-11-19", None, None),
        ("Final project", "2026-12-03", None, None),
    ]


def test_second_row_with_spaces_and_no_due_word() -> None:
    text = HEADER + "Date          Item\nNov 19, 2026  Assignment Alpha due\nDec 3, 2026   Midterm exam"
    assert rows(text) == [("Assignment Alpha", "2026-11-19", None, None), ("Midterm exam", "2026-12-03", None, None)]


# 5: a Topic column between the date and the work cell does not lose the row.
@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "Date | Topic | Due\nNov 19, 2026 | Intro | Homework 1\nDec 3, 2026 | Review | Quiz 2",
            [("Homework 1", "2026-11-19"), ("Quiz 2", "2026-12-03")],
        ),
        (
            "Week | Date | Topic | Due\n1 | Sep 10 | Intro | Homework 1\n2 | Sep 17 | Basics | Quiz 1",
            [("Homework 1", "2026-09-10"), ("Quiz 1", "2026-09-17")],
        ),
        (
            "Week | Date | Topic | Due\n1 | Sep 10 | Intro | Homework 1 due\n2 | Sep 17 | Basics | Quiz 1",
            [("Homework 1", "2026-09-10"), ("Quiz 1", "2026-09-17")],
        ),
        (
            "Date | Topic | Reading | Homework\nSep 10 | Intro | Ch 1 | HW 1\nSep 17 | Basics | Ch 2 | HW 2",
            [("HW 1", "2026-09-10"), ("HW 2", "2026-09-17")],
        ),
    ],
)
def test_tables_with_a_topic_column_keep_their_rows(text, expected) -> None:
    assert [(t, d) for t, d, _, _ in rows(HEADER + text)] == expected


def test_a_row_with_two_dates_is_not_guessed() -> None:
    items = parse(HEADER + "Week 2 | Sep 10 | Sep 12 | Quiz 1").items
    assert [(i.title, i.day) for i in items] == [("Quiz 1", None)]
    assert any("Multiple dates" in w for w in items[0].warnings)


# 6: illustration prose is no deadline.
@pytest.mark.parametrize(
    "text",
    [
        "Example: Homework 3 is due Oct 2.",
        "Sample: Homework 3 due Oct 2.",
        "Late work (e.g., Homework 3 due Oct 2) loses 10%.",
        "Late work (e.g. Homework 3 due Oct 2) loses 10%.",
        "For instance, if Homework 3 is due Oct 2 and you submit Oct 3, it is late.",
        "For example, Homework 3 due Oct 2 would be late if submitted Oct 3.",
        "Assignments such as Homework 3, due Oct 2, are graded.",
    ],
)
def test_example_prose_creates_no_draft_but_is_counted(text) -> None:
    result = parse(HEADER + text)
    assert not result.items
    assert any("skipped" in w for w in result.warnings)


def test_real_work_next_to_an_example_clause_is_kept() -> None:
    text = HEADER + "Quiz 1 due Oct 5, 2026.\nFor example, Homework 3 due Oct 2 would be late."
    assert rows(text) == [("Quiz 1", "2026-10-05", None, None)]


# 7: a title wrapped across two lines keeps its first line as title and evidence.
def test_wrapped_title_uses_the_first_line() -> None:
    item = parse(HEADER + "Assignment Alpha: write a long\nreflection on the reading, due November 19, 2026.").items[0]
    assert (item.title, item.day) == ("Assignment Alpha", "2026-11-19")
    context = item.evidence[0].context
    assert context.startswith("Assignment Alpha: write a long") and "reflection on the reading" in context


def test_task_name_then_due_then_date_on_the_next_line_is_one_sentence() -> None:
    item = parse(HEADER + "Assignment Alpha is due\nNovember 19, 2026 at 17:00.").items[0]
    assert (item.day, item.start) == ("2026-11-19", "17:00")
    assert item.evidence[0].context == "Assignment Alpha is due November 19, 2026 at 17:00."
    assert not any("neighbouring" in w for w in item.warnings)


def test_new_lowercase_free_item_lines_are_not_merged() -> None:
    text = HEADER + "Quiz 1 Oct 5, 2026\nQuiz 2 Oct 12, 2026"
    assert rows(text) == [("Quiz 1", "2026-10-05", None, None), ("Quiz 2", "2026-10-12", None, None)]


# 8: meetings.
@pytest.mark.parametrize(
    "text,label",
    [
        ("Laboratory sessions Tuesdays 3:00-5:30 pm in Room 4", "Lab"),
        ("Lab sessions Tuesdays 3:00-5:30 pm in Room 4", "Lab"),
    ],
)
def test_laboratory_sessions_are_recognised(text, label) -> None:
    proposal = extract_meetings([Page(text)], new_id(), new_id(), 2026)
    assert proposal is not None
    assert [(p.label, p.weekdays, p.start, p.end) for p in proposal.patterns] == [(label, (1,), "15:00", "17:30")]


def test_lab_sessions_prose_without_days_is_not_a_meeting() -> None:
    assert extract_meetings([Page("Lab sessions are optional and run all term.")], new_id(), new_id(), 2026) is None


@pytest.mark.parametrize("zone", ["Pacific", "PT", "IST", "Europe/Paris"])
def test_meeting_zone_other_than_the_course_zone_warns(zone) -> None:
    text = f"Lecture: Tue/Thu 09:00-10:15 {zone}"
    proposal = extract_meetings([Page(text)], new_id(), new_id(), 2026, NY)
    assert proposal is not None and proposal.patterns[0].start == "09:00"
    assert any("zone" in w and zone in w for w in proposal.warnings)


@pytest.mark.parametrize("zone", ["Eastern", "ET"])
def test_meeting_in_the_course_zone_adds_no_warning(zone) -> None:
    proposal = extract_meetings([Page(f"Lecture: Tue/Thu 09:00-10:15 {zone}")], new_id(), new_id(), 2026, NY)
    assert proposal is not None and not proposal.warnings


def test_meeting_zone_without_a_course_zone_warns() -> None:
    proposal = extract_meetings([Page("Lecture: Tue/Thu 09:00-10:15 Pacific")], new_id(), new_id(), 2026)
    assert proposal is not None and any("Pacific" in w for w in proposal.warnings)


# 9: minor.
def test_may_be_held_with_tbd_is_tentative() -> None:
    item = parse(HEADER + "A midterm exam may be held on October 20, 2026, TBD.").items[0]
    assert item.day == "2026-10-20" and any("Tentative" in w for w in item.warnings)


def test_log_is_a_work_noun_but_logging_in_is_not() -> None:
    assert rows(HEADER + "Reading log due Oct 5, 2026.") == [("Reading log", "2026-10-05", None, None)]
    daily = parse(HEADER + "Daily log due Monday through Friday at 17:00.").items
    assert [(i.title, i.day, i.date_status) for i in daily] == [("Daily log", None, "needs_date")]
    assert not parse(HEADER + "Log in to Canvas by Oct 7, 2026.").items


def test_neighbouring_date_note_quotes_the_date_without_trailing_punctuation() -> None:
    text = HEADER + "Final project: submit the written report.\nNovember 19, 2026 at 17:00."
    items = parse(text).items
    notes = [w for i in items for w in i.warnings if "neighbouring" in w]
    assert all("(November 19, 2026 at 17:00)" in n for n in notes)


def test_project_work_day_is_not_a_project_deadline() -> None:
    text = HEADER + "2026-11-19 | Thu | Project work day (HW 7 due)"
    assert [t for t, _, _, _ in rows(text)] == ["HW 7"]


def test_import_path_stores_the_converted_time_and_the_meeting_zone_warning(tmp_path) -> None:
    text = (
        "Lecture: Tue/Thu 09:00-10:15 Pacific\n"
        "Laboratory sessions Fridays 1:00-3:50 pm\n"
        "Assignment Alpha due November 19, 2026 at 17:00 PT.\n"
    )
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, NY)
        store.add_course(course)
        import_text(store, course, text)
        item = next(c for c in store.candidates(course.id) if c.title == "Assignment Alpha")
        assert (item.day, item.start) == ("2026-11-19", "20:00")
        proposal = store.meeting_proposals(course.id)[0]
        assert {p.label for p in proposal.patterns} == {"Lecture", "Lab"}
        assert any("Pacific" in w for w in proposal.warnings)
