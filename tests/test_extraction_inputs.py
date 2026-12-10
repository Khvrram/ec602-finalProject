"""Regression tests built from the exact inputs quoted in the extraction issues (#53-#69)."""

import pytest

from syllabus_app.domain import Page, new_id
from syllabus_app.extraction import extract


def parse(text: str, year: int | None = 2026, term: str = "", tz: str | None = None):
    return extract([Page(text)], new_id(), new_id(), year, term, tz)


def rows(text: str, **kw):
    return [(i.title, i.day, i.start, i.end) for i in parse(text, **kw).items]


def first(text: str, **kw):
    item = parse(text, **kw).items[0]
    return item


# 53: a number in front of a month name is the item number, never the day.
@pytest.mark.parametrize(
    "text,expected",
    [
        ("Quiz 1 Oct 5", [("Quiz 1", "2026-10-05", None, None)]),
        ("Quiz 1 Oct 5, 2026", [("Quiz 1", "2026-10-05", None, None)]),
        ("Quiz 23 Oct 5, 2026", [("Quiz 23", "2026-10-05", None, None)]),
        ("Midterm 1 Oct 5", [("Midterm 1", "2026-10-05", None, None)]),
        ("Exam 3 Oct 5", [("Exam 3", "2026-10-05", None, None)]),
        ("Homework 3 Sep 10, 2026", [("Homework 3", "2026-09-10", None, None)]),
        ("Quiz 4 Nov 20", [("Quiz 4", "2026-11-20", None, None)]),
        ("Assignment 3 Oct 12, 2026", [("Assignment 3", "2026-10-12", None, None)]),
        ("Quiz 1 Oct 5\nQuiz 2 Oct 5", [("Quiz 1", "2026-10-05", None, None), ("Quiz 2", "2026-10-05", None, None)]),
    ],
)
def test_item_number_before_month_name_is_not_the_day(text, expected) -> None:
    assert rows(text) == expected


# 54: dashes and date-first rows.
@pytest.mark.parametrize(
    "text,expected",
    [
        ("Oct 5 - Quiz 1", [("Quiz 1", "2026-10-05", None, None)]),
        ("Oct 5 – Quiz 1", [("Quiz 1", "2026-10-05", None, None)]),
        ("2026-10-20 — Midterm exam", [("Midterm exam", "2026-10-20", None, None)]),
        ("2026-10-20 - Midterm exam", [("Midterm exam", "2026-10-20", None, None)]),
        ("2026-10-20: Midterm exam", [("Midterm exam", "2026-10-20", None, None)]),
        ("Final exam — Dec 15, 2026 – 3:00–5:00 pm", [("Final exam", "2026-12-15", "15:00", "17:00")]),
        ("Dec 8, 2026 - Assignment 22", [("Assignment 22", "2026-12-08", None, None)]),
        ("| Oct 5 | Quiz 1 |", [("Quiz 1", "2026-10-05", None, None)]),
    ],
)
def test_dash_after_date_and_date_first_rows(text, expected) -> None:
    assert rows(text) == expected


def test_a_date_range_next_to_an_item_is_not_guessed() -> None:
    for text in ("Oct 5 - Oct 7 Quiz 1", "Quiz 1 Oct 5 to Oct 7"):
        item = first(text)
        assert item.day is None and item.date_status == "needs_date"


# 55: line pre-processing.
@pytest.mark.parametrize(
    "text,expected",
    [
        ("Midterm exam Wed. Oct 21, 2026", [("Midterm exam", "2026-10-21", None, None)]),
        ("Final exam: Tues. Dec 15, 3pm", [("Final exam", "2026-12-15", "15:00", None)]),
        ("Final Exam ........ Dec 15, 2026", [("Final exam", "2026-12-15", None, None)]),
        ("**Quiz 1** due _Oct 5_", [("Quiz 1", "2026-10-05", None, None)]),
        ("[Homework 1](https://x.edu/hw1) due Oct 5, 2026", [("Homework 1", "2026-10-05", None, None)]),
        ("[HW1](https://x.edu/hw1) — due Oct 5 2026", [("HW 1", "2026-10-05", None, None)]),
        ("Quiz​ 1 due Oct​ 5", [("Quiz 1", "2026-10-05", None, None)]),
        ("Home­work 7 due Oct 5", [("Homework 7", "2026-10-05", None, None)]),
    ],
)
def test_cleaned_lines(text, expected) -> None:
    assert rows(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "12/9/26, 8:00 PM Exam Schedule - Fall 2026",
        "12/9/26, 8:00 PM  Syllabus: Quiz and Exam Policy",
        "See https://example.edu/quiz/2026-10-05 for the quiz",
        "Quiz link: example.edu/2026-10-05",
        "Page 12 of the textbook: read before Quiz 2 on Oct 5, 2026\nPrinted lab reports are not accepted",
    ],
)
def test_print_stamps_urls_and_page_numbers_are_not_deadlines(text) -> None:
    items = parse(text).items
    assert all(i.day != "2026-12-09" and i.day != "2026-10-05" or i.title == "Quiz 2" for i in items)
    assert all("12/9" not in i.title for i in items)


def test_printed_is_not_a_work_noun() -> None:
    assert rows("Printed lab reports due Oct 5, 2026") == [("Lab reports", "2026-10-05", None, None)]


# 56: vocabulary.
@pytest.mark.parametrize(
    "text,title,day",
    [
        ("Quizzes due September 10, 2026", "Quizzes", "2026-09-10"),
        ("Problem sets are due Sept 10, 2026", "Problem sets", "2026-09-10"),
        ("Assignments due October 5, 2026", "Assignments", "2026-10-05"),
        ("Essay 1 due September 10, 2026", "Essay 1", "2026-09-10"),
        ("Paper 2 due October 5, 2026", "Paper 2", "2026-10-05"),
        ("Lab 3 due October 5, 2026", "Lab 3", "2026-10-05"),
        ("HW1 due October 5, 2026", "HW 1", "2026-10-05"),
        ("HW 2 due Oct 12", "HW 2", "2026-10-12"),
        ("Test 1 on October 5, 2026", "Test 1", "2026-10-05"),
        ("Reading response due October 5, 2026", "Reading response", "2026-10-05"),
        ("Discussion post due Oct 5", "Discussion post", "2026-10-05"),
        ("Final paper due October 5, 2026", "Final paper", "2026-10-05"),
        ("Lab 1 (due Oct 5)", "Lab 1", "2026-10-05"),
    ],
)
def test_work_vocabulary(text, title, day) -> None:
    items = parse(text).items
    assert [(i.title, i.day) for i in items] == [(title, day)]


@pytest.mark.parametrize(
    "text,title",
    [
        ("Homework: 8 problem sets", "Homework sets"),
        ("Three homework sets", "Homework sets"),
        ("There will be 5 homework assignments", "Homework sets"),
        ("8 homeworks, due weekly", "Homework sets"),
        ("Homework (3 sets)", "Homework sets"),
        ("5 quizzes and 2 midterms", "Quizzes and midterms"),
    ],
)
def test_counts_make_one_undated_group(text, title) -> None:
    items = parse(text).items
    assert [(i.title, i.kind, i.day) for i in items] == [(title, "group", None)]
    assert items[0].date_status == "needs_date"


# 57: several deadlines in one line.
def test_several_deadlines_in_one_line() -> None:
    assert rows("Homework 1 due Sept 9; Homework 2 due Sept 16; Homework 3 due Sept 23.") == [
        ("Homework 1", "2026-09-09", None, None),
        ("Homework 2", "2026-09-16", None, None),
        ("Homework 3", "2026-09-23", None, None),
    ]
    assert rows("Quiz 1 due Oct 5 and Quiz 2 due Oct 12.") == [
        ("Quiz 1", "2026-10-05", None, None),
        ("Quiz 2", "2026-10-12", None, None),
    ]
    assert rows("Midterm: Oct 20; Final: Dec 15.") == [
        ("Midterm exam", "2026-10-20", None, None),
        ("Final exam", "2026-12-15", None, None),
    ]
    assert rows("Project 1: Due Oct 5, Project 2: Due Nov 2") == [
        ("Project 1", "2026-10-05", None, None),
        ("Project 2", "2026-11-02", None, None),
    ]
    assert rows("Homework 1 (Sept 9), Homework 2 (Sept 16)") == [
        ("Homework 1", "2026-09-09", None, None),
        ("Homework 2", "2026-09-16", None, None),
    ]
    assert rows("Due dates: HW1 Sept 9, HW2 Sept 16") == [
        ("HW 1", "2026-09-09", None, None),
        ("HW 2", "2026-09-16", None, None),
    ]


# 58: dates and times belong to their own clause.
def test_dates_and_times_stay_in_their_clause() -> None:
    assert rows("Quiz 3 due Oct 5. Office hours Tue 2-4 pm.") == [("Quiz 3", "2026-10-05", None, None)]
    assert rows("Quiz 3 released Oct 5; due Oct 8 at 11:59 PM") == [("Quiz 3", "2026-10-08", "23:59", None)]
    assert rows("Final exam at 3pm on Dec 15, 2026") == [("Final exam", "2026-12-15", "15:00", None)]
    assert rows("Final exam 3:00-5:00 pm, Dec 15, 2026") == [("Final exam", "2026-12-15", "15:00", "17:00")]


@pytest.mark.parametrize(
    "text",
    [
        "Quiz 3 is available Oct 5 and due Oct 8",
        "Quiz 3 opens Oct 5 and closes Oct 8",
    ],
)
def test_opening_dates_do_not_become_the_deadline(text) -> None:
    items = parse(text).items
    assert len(items) == 1 and items[0].day in (None, "2026-10-08")


# 59: clock times.
@pytest.mark.parametrize(
    "text,start,end",
    [
        ("Report due Oct 5, 2026 at 11:00-12:15 pm", "11:00", "12:15"),
        ("Report due Oct 5, 2026 at noon", "12:00", None),
        ("Report due Oct 5, 2026 at 11.59 pm", "23:59", None),
        ("Report due Oct 5, 2026 by 5pm", "17:00", None),
        ("Report due Oct 5, 2026 at 17:00", "17:00", None),
        ("Report due Oct 5, 2026 at 1700", "17:00", None),
        ("Report due Oct 5, 2026 at 9 a.m.", "09:00", None),
    ],
)
def test_clock_times(text, start, end) -> None:
    item = first(text)
    assert (item.day, item.start, item.end) == ("2026-10-05", start, end)


def test_invalid_clock_time_keeps_the_day_and_warns() -> None:
    item = first("Report due Oct 5, 2026 at 25:00")
    assert item.day == "2026-10-05" and item.start is None and item.warnings


# 60: Canvas-style date-first tables and wrapped tasks.
def test_canvas_date_rows_give_dates_to_the_tasks_below() -> None:
    text = (
        "Date | Details | Due\nTue Oct 6, 2026\n  Quiz 28 - Gilgamesh\n   due by 12:30pm\n"
        "Thu Oct 8, 2026\n  Essay 2: Blue Book (10/8)\n   due by 1:45pm\n"
        "Tue Oct 13, 2026\n  RTTP Quiz (due 10/15)\n   due by 12:30pm"
    )
    assert rows(text, term="Fall") == [
        ("Quiz 28", "2026-10-06", "12:30", None),
        ("Essay 2", "2026-10-08", "13:45", None),
        ("RTTP Quiz", "2026-10-15", "12:30", None),
    ]


def test_wrapped_table_cell_keeps_its_date() -> None:
    text = (
        "Wk      Date         Topic                                  Reading       Due\n"
        "3       Sep 15       Probability, including conditional     Ch. 3         Assignment 26\n"
        "                     distributions                                        Sep 17, 2026\n"
    )
    assert ("Assignment 26", "2026-09-17", None, None) in rows(text)


def test_schedule_table_rows_with_a_leading_week_number() -> None:
    text = "13     2026-10-13          Tue       No class\n14     2026-10-20          Tue       Midterm exam - in class"
    assert rows(text) == [("Midterm exam", "2026-10-20", None, None)]


# 64: plausibility.
def test_implausible_dates_are_flagged_not_trusted() -> None:
    far = first("Quiz 15 due Feb 29, 2028")
    assert far.day is None and any("range" in w or "Invalid" in w for w in far.warnings)
    assert first("Quiz due Feb 30, 2026").day is None
    assert first("Quiz 12 due Dec 30 or Jan 2").day is None


def test_fall_term_moves_january_dates_into_the_next_year() -> None:
    item = first("Final exam retake: Jan 5", term="Fall")
    assert item.day == "2027-01-05" and any("2027" in w for w in item.warnings)


# 65: misleading prose.
@pytest.mark.parametrize(
    "text",
    [
        "Final exam review session Dec 10, 2026",
        "The quiz on Oct 5 has been cancelled",
        "There is no homework due Oct 5",
        "For example, a quiz due Oct 5 would count for 10%",
        "Last year's midterm was Oct 5, 2025",
    ],
)
def test_misleading_prose_is_not_a_deadline(text) -> None:
    assert not parse(text).items


def test_tentative_work_is_kept_with_a_warning() -> None:
    item = first("Midterm 3 (tentative) October 27, 2026")
    assert item.day == "2026-10-27" and any("Tentative" in w for w in item.warnings)


# 68: relative and unparsed deadlines become Needs date.
@pytest.mark.parametrize(
    "text",
    [
        "Project proposal due two weeks after the midterm.",
        "Homework due every other Tuesday.",
        "Final report due the day of the final exam.",
        "Midterm 2 date TBA.",
        "Quiz 3 due the week of Oct 5",
    ],
)
def test_relative_deadlines_need_a_date(text) -> None:
    items = parse(text).items
    assert items and all(i.day is None and i.date_status == "needs_date" for i in items)


# 69: titles.
@pytest.mark.parametrize(
    "text,title",
    [
        ("Lab report T18 at 3pm on October 22, 2026", "Lab report T18"),
        ("Final project proposal (two pages, single spaced) is due Oct 2, 2026 at 5pm.", "Final project proposal"),
        ("Capstone presentation December 10, 2026", "Capstone presentation"),
        ("Final examination: December 15, 2026", "Final exam"),
    ],
)
def test_titles_are_complete_and_clean(text, title) -> None:
    assert first(text).title == title


def test_course_id_and_tz_are_threaded_through() -> None:
    item = first("Quiz 1 due Oct 5, 2026 at 5pm Pacific", tz="America/New_York")
    assert (item.day, item.start) == ("2026-10-05", "20:00")
