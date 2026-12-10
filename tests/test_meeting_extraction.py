"""Weekly patterns (#63) and dated class schedules (#61, #62) read from realistic source text."""

from datetime import date
from pathlib import Path

import pytest

from plain import Pick, run_plain
from syllabus_app.application import import_text
from syllabus_app.domain import Course, Page
from syllabus_app.meetings import expand_meetings, extract_meetings, parse_weekdays
from syllabus_app.store import Store

COURSE, SOURCE = "11111111111111111111111111111111", "22222222222222222222222222222222"


def patterns(text: str, year: int = 2026) -> list[tuple[str, tuple[int, ...], str | None, str | None]]:
    result = extract_meetings([Page(text)], COURSE, SOURCE, year)
    assert result is not None, f"no class schedule found in {text!r}"
    return [(p.label, p.weekdays, p.start, p.end) for p in result.patterns]


def sessions(text: str, year: int = 2026):
    result = extract_meetings([Page(text)], COURSE, SOURCE, year)
    assert result is not None, f"no class schedule found in {text!r}"
    return result


def days(text: str) -> list[str]:
    return [s.day for s in sessions(text).sessions]


# ---- #63: weekly patterns -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "code,expected",
    [
        ("WF", (2, 4)),
        ("MTWRF", (0, 1, 2, 3, 4)),
        ("TWR", (1, 2, 3)),
        ("MF", (0, 4)),
        ("MWR", (0, 2, 3)),
        ("TF", (1, 4)),
        ("TW", (1, 2)),
        ("MT", (0, 1)),
        ("RF", (3, 4)),
        ("TThF", (1, 3, 4)),
        ("Mon-Fri", (0, 1, 2, 3, 4)),
        ("M-F", (0, 1, 2, 3, 4)),
        ("Monday through Friday", (0, 1, 2, 3, 4)),
        ("weekdays", (0, 1, 2, 3, 4)),
        ("daily", (0, 1, 2, 3, 4, 5, 6)),
        ("M-W-F", (0, 2, 4)),
    ],
)
def test_weekday_codes_and_ranges_are_detected_and_parsed(code: str, expected: tuple[int, ...]) -> None:
    assert patterns(f"Lecture: {code} 10:00-10:50 am") == [("Lecture", expected, "10:00", "10:50")]
    assert parse_weekdays(code) == expected


@pytest.mark.parametrize("answer", ["Mon-Fri", "M-F", "weekdays", "daily", "Mon through Fri", "every weekday"])
def test_review_prompt_accepts_ranges_and_weekdays(answer: str) -> None:
    assert len(parse_weekdays(answer)) in {5, 7}


@pytest.mark.parametrize("bad", ["Fri-Mon", "Funday", "", "M-Q"])
def test_weekday_prompt_still_rejects_nonsense(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_weekdays(bad)


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "Lecture: Tue 2:00-3:15 pm; Thu 3:00-4:15 pm",
            [("Lecture", (1,), "14:00", "15:15"), ("Lecture", (3,), "15:00", "16:15")],
        ),
        (
            "Lecture: MWF 11-11:50 am and Th 3-4",
            [("Lecture", (0, 2, 4), "11:00", "11:50"), ("Lecture", (3,), "15:00", "16:00")],
        ),
        ("Class: T 3:00-4:15 PM; R 3:00-4:15 PM", [("Class", (1, 3), "15:00", "16:15")]),
        (
            "Meeting Times:\nMondays 12:00 - 1:30 pm\nFridays 9:00 - 10:30 am",
            [("Class", (0,), "12:00", "13:30"), ("Class", (4,), "09:00", "10:30")],
        ),
    ],
)
def test_every_block_after_a_label_yields_its_own_pattern(text: str, expected: list) -> None:
    assert patterns(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Time: TR 9:30 - 10:45", ("Class", (1, 3), "09:30", "10:45")),
        ("Days/Times: TR 11:00-12:15", ("Class", (1, 3), "11:00", "12:15")),
        ("Meets MWF 10:00-10:50", ("Class", (0, 2, 4), "10:00", "10:50")),
        ("When: Tuesdays and Thursdays 11:00-12:15", ("Class", (1, 3), "11:00", "12:15")),
        ("Section 01 meets TR 2:00-3:15", ("Class", (1, 3), "14:00", "15:15")),
        ("MWF 8:00-8:50am Lecture", ("Lecture", (0, 2, 4), "08:00", "08:50")),
        ("Lec A1: MWF 9:00-9:50", ("Lecture", (0, 2, 4), "09:00", "09:50")),
        ("Class Schedule: Tues. & Thurs., 11:00 a.m.-12:15 p.m.", ("Class", (1, 3), "11:00", "12:15")),
        ("The class meets from 2:00 to 3:15 on Tuesdays and Thursdays", ("Class", (1, 3), "14:00", "15:15")),
        ("Lecture: 10-10:50am MWF", ("Lecture", (0, 2, 4), "10:00", "10:50")),
        ("Discussion: Th 4:00-4:50", ("Discussion", (3,), "16:00", "16:50")),
        ("Lab: Tue 2:00-4:50 pm", ("Lab", (1,), "14:00", "16:50")),
        ("Recitation: F 9:00-9:50 am", ("Recitation", (4,), "09:00", "09:50")),
        ("Seminar: W 6:00-8:00 pm", ("Seminar", (2,), "18:00", "20:00")),
        ("Lectures:  Tue + Thu, 5:30-7:15 pm (PHO 201)", ("Lecture", (1, 3), "17:30", "19:15")),
        ("Lecture: 11:00-12:15 pm TTh", ("Lecture", (1, 3), "11:00", "12:15")),
    ],
)
def test_other_labels_orders_and_lab_discussion_sections(text: str, expected: tuple) -> None:
    assert patterns(text) == [expected]


def test_lecture_discussion_and_lab_are_separate_proposals_and_office_hours_stay_out() -> None:
    text = (
        "Office hours: Wed 4:30-5:30 pm\nLecture: MWF 10:00-10:50 am\n"
        "Discussion: Th 4:00-4:50 pm\nLab: Tue 2:00-4:50 pm\nTA hours: Fri 1:00-3:00 pm in the lab"
    )
    assert patterns(text) == [
        ("Lecture", (0, 2, 4), "10:00", "10:50"),
        ("Discussion", (3,), "16:00", "16:50"),
        ("Lab", (1,), "14:00", "16:50"),
    ]


@pytest.mark.parametrize(
    "text",
    [
        "Lab report W7-3 due Sat Oct 24 at 5:00 PM.",
        "Weekly quiz every Friday at 9am.",
        "Reading response: due before class each week.",
        "Class meets as usual (see schedule).",
        "Homework due Friday 5:00 pm\nProject milestone on Mon 3-4",
    ],
)
def test_deadline_prose_is_never_a_class_pattern(text: str) -> None:
    assert extract_meetings([Page(text)], COURSE, SOURCE, 2026) is None


def test_hour_range_without_am_pm_uses_school_hours() -> None:
    assert patterns("Lecture: TR 9:30 - 10:45") == [("Lecture", (1, 3), "09:30", "10:45")]
    assert patterns("Lecture: TR 1:30-3:15") == [("Lecture", (1, 3), "13:30", "15:15")]
    assert patterns("Lecture: TR 11:00-12:15 pm") == [("Lecture", (1, 3), "11:00", "12:15")]
    assert patterns("Lecture: TR 12:00-1:30 pm") == [("Lecture", (1, 3), "12:00", "13:30")]


def test_every_other_week_cannot_be_expanded_and_says_so() -> None:
    result = extract_meetings([Page("Lecture: every other Tuesday 2:00-3:15 pm")], COURSE, SOURCE, 2026)
    assert result and any("every other" in w.lower() or "alternat" in w.lower() for w in result.warnings)


# ---- #61: dated class schedules ---------------------------------------------------------------------------

SLASH_SCHEDULE = (
    "Lecture: TR 2:00-3:15 pm\nCourse Schedule\n# Date Topic\n1 9/3 Intro\n2 9/8 Basics\n3 9/10 Loops\n4 9/15 Funcs"
)


def test_slash_date_schedule_offers_all_four_sessions() -> None:
    result = sessions(SLASH_SCHEDULE)
    assert result.dated
    assert [(s.day, s.title) for s in result.sessions] == [
        ("2026-09-03", "Intro"),
        ("2026-09-08", "Basics"),
        ("2026-09-10", "Loops"),
        ("2026-09-15", "Funcs"),
    ]


def test_ambiguous_slash_dates_use_the_weekday_when_nothing_else_settles_them() -> None:
    assert days("Lecture: TR 2:00-3:15 pm\nSchedule\n9/3 Intro\n9/8 Basics\n10/6 Loops") == [
        "2026-09-03",
        "2026-09-08",
        "2026-10-06",
    ]
    # Day-first, settled by the Day column.
    assert days("Schedule\n3/9 Thu Intro\n8/9 Tue Basics\n10/9 Thu Loops") == ["2026-09-03", "2026-09-08", "2026-09-10"]


def test_truly_ambiguous_slash_dates_stay_unresolved_and_weekly_pattern_is_offered() -> None:
    result = sessions("Lecture: Tue 9:00-9:50 am\nSchedule\n1/2 Intro\n3/4 Basics")
    assert not result.dated and not result.sessions and result.patterns
    assert any("Ambiguous" in w for w in result.warnings)


@pytest.mark.parametrize(
    "row",
    [
        "Week 1 | Sep 3 | Intro",
        "Wk 1 Sep 3 Intro",
        "Lecture 1: Sep 3 Intro",
        "Session 1 - Sep 3 - Intro",
        "#1 Sep 3 Intro",
        "1. Sep 3 Intro",
        "Day 1 Sep 3: Intro",
        "Thu, Sep 3: Intro",
        "Sep 3 (Thu): Intro",
        "Sep 3 Thu Intro",
    ],
)
def test_every_row_format_yields_its_session_with_a_clean_title(row: str) -> None:
    result = sessions(f"Schedule\n{row}\nSep 8 Basics")
    assert result.dated
    assert [(s.day, s.title) for s in result.sessions] == [("2026-09-03", "Intro"), ("2026-09-08", "Basics")]


def test_inline_schedule_keeps_its_first_row() -> None:
    result = sessions("Schedule: Sep 3 Intro; Sep 8 Basics")
    assert [(s.day, s.title) for s in result.sessions] == [("2026-09-03", "Intro"), ("2026-09-08", "Basics")]


def test_date_lists_in_one_row_make_each_a_session() -> None:
    result = sessions(
        "Schedule\nWeek 1 9/1, 9/3: Introduction; Quiz 39 (due 9/3)\nWeek 2 9/8, 9/10: Basics\nWeek 3 9/15: Loops"
    )
    assert [(s.day, s.title) for s in result.sessions] == [
        ("2026-09-01", "Introduction"),
        ("2026-09-03", "Introduction"),
        ("2026-09-08", "Basics"),
        ("2026-09-10", "Basics"),
        ("2026-09-15", "Loops"),
    ]


@pytest.mark.parametrize(
    "row",
    [
        "Sep 3 - Sep 4: Intro",
        "Sep 8-9: Basics",
        "Sep 8 to 9: Basics",
        "Sep 8 through Sep 9: Basics",
        "Week of Sep 7: Intro",
    ],
)
def test_ranges_and_week_of_rows_are_unresolved_not_reduced_to_one_day(row: str) -> None:
    result = sessions(f"Lecture: TR 2:00-3:15 pm\nSchedule\n{row}\nSep 10 Loops\nSep 15 Funcs")
    assert result.dated and [s.day for s in result.sessions] == ["2026-09-10", "2026-09-15"]
    assert any("Unresolved schedule row" in w and row in w for w in result.warnings)


def test_mostly_unresolved_schedule_falls_back_to_the_weekly_pattern() -> None:
    result = sessions("Lecture: TR 2:00-3:15 pm\nSchedule\nWeek of Sep 7: Intro\nWeek of Sep 14: Basics\nSep 21 Loops")
    assert not result.dated and not result.sessions and len(result.patterns) == 1
    assert any("weekly pattern" in w for w in result.warnings)


def test_weekday_that_disagrees_with_the_date_is_flagged() -> None:
    result = sessions("Schedule\nSep 3 (Tue): Intro\nSep 8 Basics")
    assert [s.day for s in result.sessions] == ["2026-09-03", "2026-09-08"]
    assert any("does not match" in w for w in result.warnings)


def test_titles_have_no_weekday_prefix_notes_column_or_cut_words() -> None:
    text = """Schedule
#  DATE        DAY   TOPIC                                          NOTES
1  2026-09-03  Thu   The course, and what is left for you to do    First class
                     and the shell
2  2026-09-08  Tue   Operators, math, functions and methods;
                     Loops, and one line taken apart               Quiz 1
22 2026-11-19  Thu   Testing and tools                             Last class before
                                                                   the break
"""
    assert [s.title for s in sessions(text).sessions] == [
        "The course, and what is left for you to do and the shell",
        "Operators, math, functions and methods; Loops, and one line taken apart",
        "Testing and tools",
    ]


# ---- #62: row selection ------------------------------------------------------------------------------------


def test_rows_with_a_due_note_stay_sessions_but_pure_deadlines_do_not() -> None:
    result = sessions("Schedule\nSep 10 Loops (HW 2 due)\nSep 15 Basics; HW 3 due\nSep 8 Paper 1 due\nSep 17 Objects")
    assert [(s.day, s.title) for s in result.sessions] == [
        ("2026-09-10", "Loops"),
        ("2026-09-15", "Basics"),
        ("2026-09-17", "Objects"),
    ]


def test_important_dates_after_the_schedule_are_not_classes() -> None:
    text = (
        "Schedule\nSep 3 Intro\nSep 8 Basics\n\nImportant dates\nSep 12 Last day to drop a course\n"
        "Nov 3 Withdrawal deadline\nDec 15 Final exam"
    )
    assert days(text) == ["2026-09-03", "2026-09-08"]


def test_date_only_deadline_lists_after_a_schedule_are_not_classes() -> None:
    text = (
        "Schedule\nSep 3 Intro\nSep 8 Basics\n\nDate-first deadline list\nTue Oct 6, 2026\n  Quiz 28\n"
        "  due by 12:30pm\nThu Oct 8, 2026\n  Essay 2\nTue Oct 13, 2026\n"
    )
    assert days(text) == ["2026-09-03", "2026-09-08"]


def test_registrar_blocks_without_a_gap_still_end_the_schedule() -> None:
    text = "Schedule\nSep 3 Intro\nSep 8 Basics\nImportant Dates\nSep 12 Last day to add\nOct 1 Last day to drop"
    assert days(text) == ["2026-09-03", "2026-09-08"]


def test_named_holidays_and_closures_are_excluded_but_reviews_are_kept() -> None:
    text = (
        "Schedule\nSep 3 Intro\nSep 7 Labor Day\nSep 8 University closed\nSep 15 No school\nSep 22 Reading period\n"
        "Nov 26 Thanksgiving\nSep 10 Exam 1 review\nSep 17 Quiz review\nSep 24 Midterm review\n"
        "Oct 1 Review for final exam"
    )
    result = sessions(text)
    assert {"2026-09-07", "2026-09-08", "2026-09-15", "2026-09-22", "2026-11-26"} <= set(result.excluded)
    assert [s.day for s in result.sessions] == ["2026-09-03", "2026-09-10", "2026-09-17", "2026-09-24", "2026-10-01"]


def test_real_exams_are_still_removed_from_class_days() -> None:
    result = sessions("Schedule\nSep 3 Intro\nSep 17 Midterm exam\nSep 22 Final exam\nSep 24 Basics")
    assert [s.day for s in result.sessions] == ["2026-09-03", "2026-09-24"]
    assert {"2026-09-17", "2026-09-22"} <= set(result.excluded)


@pytest.mark.parametrize(
    "heading",
    [
        "Tentative Course Schedule",
        "Course Calendar",
        "Weekly Outline",
        "Detailed Schedule",
        "Anticipated Weekly Subject Matter and Assignment Schedule:",
        "Schedule of Topics",
        "Class Schedule",
        "15. Class Schedule",
        "Schedule",
    ],
)
def test_common_schedule_headings_start_a_dated_schedule(heading: str) -> None:
    assert days(f"{heading}\nSep 3 Intro\nSep 8 Basics") == ["2026-09-03", "2026-09-08"]


def test_block_of_date_first_rows_is_a_schedule_without_a_heading() -> None:
    text = "Sep 3 Intro\nSep 8 Basics\nSep 10 Loops\nSep 15 Functions\nSep 17 Objects"
    assert days(text) == ["2026-09-03", "2026-09-08", "2026-09-10", "2026-09-15", "2026-09-17"]


def test_short_or_deadline_date_lists_without_a_heading_are_not_schedules() -> None:
    assert extract_meetings([Page("Sep 3 Intro\nSep 8 Basics\nSep 10 Loops")], COURSE, SOURCE, 2026) is None
    deadlines = (
        "Important dates\nSep 3 Quiz 1 due\nSep 8 Essay due\nSep 10 Report due\nSep 15 Project due\n"
        "Sep 17 Final project"
    )
    assert extract_meetings([Page(deadlines)], COURSE, SOURCE, 2026) is None


def test_stress_style_schedule_followed_by_an_important_dates_block() -> None:
    text = """15. Class Schedule
Twenty-eight meetings, Tue/Thu 1:30-3:15 pm (Room 203). Final exam: Tue Dec 15, 3:00-5:00 pm.
#  Date        Day  Topic                                        Notes
1  2026-09-01  Tue  Topic number 1: standard content
2  2026-09-03  Thu  First class; Setup and tools
3  2026-09-08  Tue  Topic number 3: standard content
   2026-10-13  Tue  No class: Monday schedule
4  2026-10-15  Thu  Topic number 13: standard content
5  2026-10-20  Tue  Midterm exam - in class, on paper
6  2026-11-19  Thu  Project work day (HW 7 due)
   2026-11-24  Tue  Thanksgiving recess - no class
7  2026-12-03  Thu  Review for final exam
8  2026-12-08  Tue  Last class; HW 8 due

Important dates (not class sessions)
2026-09-11 Last day to add or drop a course
2026-10-30 Last day to withdraw
2026-12-15 Final exam
Grading and policies
Policies: attendance is expected at every class meeting.
"""
    result = sessions(text)
    listed = [s for s in result.sessions if not s.title.startswith("Class (")]
    assert [s.day for s in listed] == [
        "2026-09-01",
        "2026-09-03",
        "2026-09-08",
        "2026-10-15",
        "2026-11-19",
        "2026-12-03",
        "2026-12-08",
    ]
    # Tue/Thu days between close rows with no row of their own are added from the pattern and flagged (#146);
    # the 5-week gaps (a likely break) and the listed no-class days are not.
    filled = [s.day for s in result.sessions if s.title.startswith("Class (")]
    assert filled == ["2026-11-26", "2026-12-01"]
    assert any("2 class day(s) on the weekly pattern have no row" in w for w in result.warnings)
    assert {"2026-10-13", "2026-10-20", "2026-11-24"} <= set(result.excluded)
    assert result.patterns[0].weekdays == (1, 3)
    assert all(s.title.split()[0] not in {"Tue", "Thu"} for s in listed)


def test_office_hours_rows_in_a_schedule_stay_out() -> None:
    text = "Office hours\nSchedule\n2026-09-01 | Student consultation | 13:00-14:00"
    assert extract_meetings([Page(text)], COURSE, SOURCE, 2026) is None


def test_print_stamps_and_page_counters_are_not_schedule_rows() -> None:
    text = "9/3/26, 10:15 AM\nSchedule\nSep 3 Intro\nSep 8 Basics\nPage 2 of 9\nPrinted on Sep 9, 2026"
    assert days(text) == ["2026-09-03", "2026-09-08"]


# ---- OCR provenance --------------------------------------------------------------------------------------------


def test_low_confidence_ocr_dates_are_not_auto_accepted() -> None:
    text = "Schedule\n1  2026-09-03  Thu  Intro\n2  2026-09-08  Tue  Basics\n3  2026-09-11  Thu  Loops"
    page = Page(text, True, uncertain=("2026-09-11", "2026-09-08"))
    result = extract_meetings([page], COURSE, SOURCE, 2026)
    assert result and [s.day for s in result.sessions] == ["2026-09-03", "2026-09-08"]  # 09-11 is not a Thursday
    assert any("Low-confidence OCR" in w and "2026-09-11" in w for w in result.warnings)
    assert any("weekday agrees" in w for w in result.warnings)


# ---- noisy OCR titles (#136) -----------------------------------------------------------------------------

OCR_SUMMARY = """Course Summary
Class meets Tuesday and Thursday 12:30-1:45pm
Week 6 9/22, 9/24: Reading the Past, Essay 2
Week 8 10/6, 10/8: Reading the Past, Essay 3
wWwes on   : ons
bod.asp), Essay 4
Week 9 10/13, 10/15: Romans and the epic
Fri Oct 16, 2026  class)  due by 11:59pm
Week 10 10/20, 10/22: zxq
"""
OCR_BOXES = ("wWwes on : ons", "zxq", "X")


def ocr_sessions(boxes: tuple[str, ...] = OCR_BOXES):
    result = extract_meetings([Page(OCR_SUMMARY, True, uncertain=boxes)], COURSE, SOURCE, 2026)
    assert result is not None
    return {s.day: s for s in result.sessions}


def test_ocr_noise_urls_and_deadline_phrases_are_dropped_from_session_titles() -> None:
    found = ocr_sessions()
    assert found["2026-09-22"].title == "Reading the Past"  # "Essay 2" is reported as a deadline
    assert found["2026-10-06"].title == "Reading the Past"  # low-confidence box and ".asp)" fragment gone
    assert found["2026-10-13"].title == "Romans and the epic"


def test_mostly_noise_titles_fall_back_to_class_and_keep_the_raw_text_as_evidence() -> None:
    session = ocr_sessions()["2026-10-20"]
    assert session.title == "Class (Tue)"
    assert "zxq" in session.evidence.context and "OCR noise" in session.evidence.inference


def test_a_torn_due_line_is_not_a_class_session_and_its_time_is_not_a_class_time() -> None:
    found = ocr_sessions()
    assert "2026-10-16" not in found  # a Friday fragment of "(... for class) due by 11:59pm"
    assert all(s.start != "23:59" for s in found.values())


def test_digital_titles_are_untouched_by_the_ocr_clean_up() -> None:
    result = extract_meetings([Page(OCR_SUMMARY)], COURSE, SOURCE, 2026)
    assert result and {s.title for s in result.sessions if s.day == "2026-09-22"} == {"Reading the Past, Essay 2"}


def test_noisy_fallback_titles_are_not_prefixed_again_when_generated(workspace) -> None:
    store, course = workspace
    result = extract_meetings([Page(OCR_SUMMARY, True, uncertain=OCR_BOXES)], course.id, SOURCE, 2026)
    assert result
    items = expand_meetings(result, course, (1, 3), "12:30", "13:45", date(2026, 9, 1), date(2026, 12, 15), set())
    titles = {i.day: i.title for i in items}
    assert titles["2026-10-20"] == "Class (Tue)"
    assert titles["2026-09-22"] == "Class: Reading the Past"


# ---- titles and the plain review flow -----------------------------------------------------------------------


@pytest.fixture
def workspace(tmp_path: Path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    yield store, course
    store.close()


def test_class_titles_have_no_redundant_prefix_for_generic_sessions(workspace) -> None:
    store, course = workspace
    import_text(store, course, "Lecture times: T TR 13:30-15:15")
    weekly = store.meeting_proposals(course.id)[0]
    items = expand_meetings(
        weekly, course, (1,), "13:00", "14:00", date(2026, 9, 1), date(2026, 9, 8), set(), pattern=weekly.patterns[0]
    )
    assert {i.title for i in items} == {weekly.patterns[0].label}
    dated = extract_meetings([Page(SLASH_SCHEDULE)], course.id, weekly.source_id, 2026)
    assert dated
    items = expand_meetings(dated, course, (1, 3), "14:00", "15:15", date(2026, 9, 1), date(2026, 9, 30), set())
    assert [i.title for i in items] == ["Class: Intro", "Class: Basics", "Class: Loops", "Class: Funcs"]


def test_slash_schedule_end_to_end_through_the_plain_class_meetings_review(workspace) -> None:
    store, course = workspace
    import_text(store, course, SLASH_SCHEDULE)
    transcript = run_plain(
        store,
        [
            Pick("Review"),
            Pick("Class meetings"),
            Pick("Pasted announcement"),
            "2026-09-01",
            "2026-12-20",
            "-",
            "",
            "",
            "15",
            "yes",
            Pick("Quit"),
        ],
    )
    assert [(i.day, i.title, i.start, i.end) for i in sorted(store.items(), key=lambda i: i.day or "")] == [
        ("2026-09-03", "Class: Intro", "14:00", "15:15"),
        ("2026-09-08", "Class: Basics", "14:00", "15:15"),
        ("2026-09-10", "Class: Loops", "14:00", "15:15"),
        ("2026-09-15", "Class: Funcs", "14:00", "15:15"),
    ]
    assert "Using dated sessions" in transcript and "Confirm weekdays" not in transcript
