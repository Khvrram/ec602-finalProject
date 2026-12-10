"""Regression tests for the final extraction re-audit (#142-#150)."""

from contextlib import closing
import time

import pytest

from plain import Script
from syllabus_app.application import import_text, language_note, pasted_identity
from syllabus_app.dates import find_dates, parse_date
from syllabus_app.domain import Course, Page, new_id
from syllabus_app.extraction import extract
from syllabus_app.meetings import extract_meetings
from syllabus_app.store import Store
from syllabus_app.terminal import Terminal

NY = "America/New_York"
COURSE, SOURCE = "11111111111111111111111111111111", "22222222222222222222222222222222"


def items(text: str, term: str = "Fall 2026", year: int = 2026):
    return extract([Page(text)], new_id(), new_id(), year, term, NY).items


def rows(text: str, **kw):
    return [(i.title, i.day, i.start, i.end) for i in items(text, **kw)]


def meetings(text: str, term: str = "Fall 2026"):
    result = extract_meetings([Page(text)], COURSE, SOURCE, 2026, NY, term)
    assert result is not None
    return result


# ---- #142: a cell with date and time ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Exam 1          Oct 8, 6:30 PM", ("Exam 1", "2026-10-08", "18:30", None)),
        ("Exam 1  |  Oct 8, 6:30 PM", ("Exam 1", "2026-10-08", "18:30", None)),
        ("Final Exam ............... Monday, Dec 14, 1:00 PM", ("Final exam", "2026-12-14", "13:00", None)),
        ("Homework 1      Sep 14, 11:59 PM", ("Homework 1", "2026-09-14", "23:59", None)),
        ("Item | When\nExam 2 | Thu Oct 8, 6:30 PM - 8:00 PM", ("Exam 2", "2026-10-08", "18:30", "20:00")),
    ],
)
def test_row_with_date_and_time_in_one_cell_is_proposed(text, expected) -> None:
    assert rows(text) == [expected]


# ---- #143: wrapped titles ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "Programming Assignment 3: Binary\nSearch Trees due September 10, 2026",
            ("Programming Assignment 3", "2026-09-10", None),
        ),
        (
            "Lab Report 4 (Titration of Weak\nAcids) due Friday, Nov 6 at 11:59 PM",
            ("Lab Report 4", "2026-11-06", "23:59"),
        ),
        ("Project 2: Linear Regression and\nGradient Descent - due Oct 14", ("Project 2", "2026-10-14", None)),
        (
            "Problem Set 3 on chapters 4 and\n5 is due September 10, 2026 at 5pm",
            ("Problem Set 3", "2026-09-10", "17:00"),
        ),
    ],
)
def test_wrapped_title_with_the_due_date_on_the_second_line(text, expected) -> None:
    title, day, start = expected
    assert rows(text) == [(title, day, start, None)]


def test_wrapped_quiz_title_with_the_date_on_a_neighbouring_row_is_not_dropped() -> None:
    text = "Thu Sep 3, 2026  due by 12:30pm\nQuiz 4-Iliad XVI, XVIII, XXII,\nXXIV due by 12:30pm\nTue Sep 8, 2026"
    found = items(text)
    assert [i.title for i in found] == ["Quiz 4-Iliad"]
    assert found[0].start == "12:30"
    assert any("row above" in w for w in found[0].warnings)  # the choice between the two dates is offered


def test_a_date_row_after_a_title_line_is_not_glued_to_it() -> None:
    # A "Final Exam" title line, then a different row ("Thu Dec 3 Review due ..."): the date comes first, so no join.
    found = items("Session 30 - Final Exam\nThu Dec 3, 2026  Review  due by 12:30pm")
    assert not any(i.day == "2026-12-03" for i in found)


def test_due_time_line_after_a_sentence_end_keeps_its_time() -> None:
    found = items("Essay 1: Blue Book (9/10).\ndue by 1:45pm")
    assert [(i.title, i.start) for i in found] == [("Essay 1", "13:45")]


# ---- #144: relative offsets from an anchor date -------------------------------------------------------------


@pytest.mark.parametrize(
    "text,day,phrase",
    [
        ("HW2 due one week after Oct 5", "2026-10-12", "one week after Oct 5"),
        ("HW1 due 2 weeks from Sep 1", "2026-09-15", "2 weeks from Sep 1"),
        ("HW3 due 3 days after Oct 5, 2026", "2026-10-08", "3 days after Oct 5, 2026"),
        ("Project due 1 week before Dec 15", "2026-12-08", "1 week before Dec 15"),
        ("Quiz 2 due the day after Oct 5", "2026-10-06", "the day after Oct 5"),
    ],
)
def test_offset_from_an_anchor_date_is_computed_and_flagged(text, day, phrase) -> None:
    (item,) = items(text)
    assert item.day == day and item.date_status == "needs_review"
    assert any(w.startswith("Computed from") and phrase in w for w in item.warnings)


# ---- #145: several date/work pairs on one row ---------------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "Sep 15     HW 1 due                    Sep 22     HW 2 due",
            [("HW 1", "2026-09-15"), ("HW 2", "2026-09-22")],
        ),
        ("Sep 14 (Mon) | HW 1 due | Sep 21 (Mon) | HW 2 due", [("HW 1", "2026-09-14"), ("HW 2", "2026-09-21")]),
        (
            "Sep 14 | HW 1 due | Sep 21 | HW 2 due | Sep 28 | HW 3 due",
            [("HW 1", "2026-09-14"), ("HW 2", "2026-09-21"), ("HW 3", "2026-09-28")],
        ),
        ("HW 1 due | Sep 14 | HW 2 due | Sep 21", [("HW 1", "2026-09-14"), ("HW 2", "2026-09-21")]),
        (
            "Sep 29 Midterm exam   Oct 6 Project proposal due",
            [("Midterm exam", "2026-09-29"), ("Project proposal", "2026-10-06")],
        ),
    ],
)
def test_each_work_cell_takes_the_nearest_date_on_its_side(text, expected) -> None:
    assert [(i.title, i.day) for i in items(text)] == expected


def test_single_pair_table_with_a_topic_column_is_unchanged() -> None:
    assert [(i.title, i.day) for i in items("Sep 15 | Loops and recursion | HW 1 due")] == [("HW 1", "2026-09-15")]


# ---- #146 / #147: class schedules ---------------------------------------------------------------------------

PATTERN = "Class meets Tuesday and Thursday 2:00-3:15 pm.\nSchedule\n"


def test_pattern_days_without_a_dated_row_are_added_with_a_warning() -> None:
    text = PATTERN + "\n".join(
        f"{d}  Topic {i}" for i, d in enumerate(["Sep 1", "Sep 3", "Sep 15", "Sep 17", "Sep 22", "Sep 24"])
    )
    result = meetings(text)
    days = [s.day for s in result.sessions]
    assert days == sorted(days)
    assert {"2026-09-08", "2026-09-10"} <= set(days)  # the two missing Tue/Thu
    filled = [s for s in result.sessions if s.day in {"2026-09-08", "2026-09-10"}]
    assert [s.title for s in filled] == ["Class (Tue)", "Class (Thu)"]
    assert all((s.start, s.end) == ("14:00", "15:15") for s in filled)
    assert any("2 class day(s) on the weekly pattern have no row" in w for w in result.warnings)


def test_no_class_days_are_not_filled_and_same_day_rows_merge() -> None:
    text = (
        "Class meets Tuesday and Thursday 2:00-3:15 pm.\nNo class: Sep 8, Oct 13\n" + "Schedule\n"
        "Sep 1  Intro\nSep 3  Basics\nSep 10 Loops\nSep 10 Quiz review\nSep 15 More\n"
    )
    result = meetings(text)
    assert "2026-09-08" in result.excluded
    assert "2026-09-08" not in [s.day for s in result.sessions]
    on_sep_10 = [s for s in result.sessions if s.day == "2026-09-10"]
    assert len(on_sep_10) == 1 and "Loops" in on_sep_10[0].title and "Quiz review" in on_sep_10[0].title


def test_a_long_gap_is_a_break_and_other_sections_are_not_filled() -> None:
    gap = PATTERN + "Dec 1  Last\nDec 3  Wrap\nJan 12 Back\nJan 14 More"
    days = [s.day for s in meetings(gap).sessions]
    assert days == ["2026-12-01", "2026-12-03", "2027-01-12", "2027-01-14"]  # the winter break is not filled
    other = (
        "Lecture MWF 10:00-10:50. Class meets Tuesday Thursday 1:30-2:45.\nSchedule\n"
        "Sep 1  A\nSep 3  B\nSep 8  C\nSep 10 D\nSep 15 E\nSep 22 F\n"
    )
    assert not any(s.day in {"2026-09-02", "2026-09-04"} for s in meetings(other).sessions)  # MWF: not the rows' days


def test_stray_punctuation_is_removed_from_class_titles() -> None:
    text = PATTERN + "Sep 1  Intro\nSep 3  Reading, due by 5pm. Books VII\nSep 8  Next\nSep 10 More"
    assert all(",." not in s.title for s in meetings(text).sessions)


def test_january_class_rows_in_a_fall_term_go_to_next_year() -> None:
    text = PATTERN + "12/1  Review\n12/3  Last class\n1/12  Spring start\n1/14  More"
    result = meetings(text)
    assert [s.day for s in result.sessions if s.title in {"Spring start", "More"}] == ["2027-01-12", "2027-01-14"]
    assert any("placed in 2027" in w for w in result.warnings)


def test_year_rollover_without_a_term_follows_an_autumn_date() -> None:
    text = PATTERN + "12/1  Review\n12/3  Last class\n1/12  Spring start\n1/14  More"
    result = meetings(text, term="")
    assert [s.day for s in result.sessions if s.title in {"Spring start", "More"}] == ["2027-01-12", "2027-01-14"]


def test_spring_term_and_explicit_years_are_left_alone() -> None:
    result = meetings(PATTERN + "1/12  A\n1/14  B\n1/19  C\n1/21  D", term="Spring 2026")
    assert [s.day for s in result.sessions][:2] == ["2026-01-12", "2026-01-14"]
    explicit = meetings(PATTERN + "Jan 12, 2026  A\nJan 14, 2026  B\nJan 19, 2026  C\nJan 21, 2026  D")
    assert [s.day for s in explicit.sessions][:2] == ["2026-01-12", "2026-01-14"]


# ---- #148: the same exam, with and without a time -----------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "Final exam: Tue Dec 15, 3:00-5:00 pm in room 101.\nImportant dates: Final exam Dec 15 (all students).",
            ("Final exam", "2026-12-15", "15:00", "17:00"),
        ),
        (
            "Final exam Dec 15.\nFinal exam: Tue Dec 15, 3:00-5:00 pm in room 101.",
            ("Final exam", "2026-12-15", "15:00", "17:00"),
        ),
        ("Midterm exam: Oct 20 at 6 pm.\nReminder: Midterm on Oct 20.", ("Midterm exam", "2026-10-20", "18:00", None)),
    ],
)
def test_all_day_and_timed_mentions_of_one_exam_merge_into_the_timed_one(text, expected) -> None:
    found = items(text)
    assert [(i.title, i.day, i.start, i.end) for i in found] == [expected]
    assert len(found[0].evidence) == 2 and not found[0].all_day


def test_two_different_times_stay_separate() -> None:
    assert len(items("Final exam: Dec 15 at 3 pm.\nFinal exam: Dec 15 at 6 pm.")) == 2


# ---- #149: deadlines whose noun is not recognised ------------------------------------------------------------


@pytest.mark.parametrize(
    "text,title,day",
    [
        ("Chapter 3 summary due Sep 21", "Chapter 3 summary", "2026-09-21"),
        ("Reading 3 due Sep 21", "Reading 3", "2026-09-21"),
        ("Prototype due Oct 28", "Prototype", "2026-10-28"),
    ],
)
def test_unrecognised_noun_with_a_due_cue_becomes_a_visible_proposal(text, title, day) -> None:
    (item,) = items(text)
    assert (item.title, item.day) == (title, day)
    assert any("work type was not recognised" in w for w in item.warnings)


def test_two_unrecognised_deadlines_in_one_line() -> None:
    assert [(i.title, i.day) for i in items("A1 due Sep 14; A2 due Sep 28")] == [
        ("A1", "2026-09-14"),
        ("A2", "2026-09-28"),
    ]


def test_exam_date_list_and_final_with_a_weight_are_not_dropped() -> None:
    (listing,) = items("Exam dates: Oct 14, Nov 18, Dec 16.")
    assert listing.day is None and listing.date_status == "needs_date" and "Multiple dates" in listing.warnings[0]
    assert rows("Final (35%) - December 15") == [("Final exam", "2026-12-15", None, None)]


@pytest.mark.parametrize(
    "text", ["Due Sep 14", "Please note that late work is due within 24 hours", "Class: due Sep 14"]
)
def test_filler_only_text_before_a_cue_is_not_a_title(text) -> None:
    assert not [i for i in items(text) if i.title.casefold() in {"class", "please note"}]


# ---- #150: low-severity roll-up --------------------------------------------------------------------------------


def test_titles_keep_a_lowercase_lead_and_writing() -> None:
    assert rows("progress report due Jan 12")[0][0] == "Progress report"
    assert rows("Writing Assignment #2 due Sep 20")[0][0] == "Writing Assignment 2"
    assert rows("upload report due Sep 20")[0][0] == "Report"  # a verb is not part of the title


def test_parenthesised_time_range_after_the_exam_name_is_used() -> None:
    assert rows("Dec 15 - Final Exam (3-5 pm)") == [("Final exam", "2026-12-15", "15:00", "17:00")]
    assert rows("Dec 15 - Final Exam (class meets 3-5 pm)")[0][2] is None  # a side note still is not a time


def test_due_by_time_wins_over_a_class_word_before_it() -> None:
    (item,) = items("RTTP Essay 2 (3rd essay for\nFri Oct 16, 2026 class)  due by 11:59pm")
    assert (item.title, item.day, item.start) == ("RTTP Essay 2", "2026-10-16", "23:59")


@pytest.mark.parametrize(
    "text,labels",
    [
        ("Lecture MWF 13:00-13:50, Lab Th 14:00-16:50", [("Lecture", (0, 2, 4)), ("Lab", (3,))]),
        ("Lecture: MW 10:00-11:15. Discussion: F 12:00-12:50.", [("Lecture", (0, 2)), ("Discussion", (4,))]),
    ],
)
def test_second_inline_pattern_keeps_its_own_label(text, labels) -> None:
    assert [(p.label, p.weekdays) for p in meetings(text).patterns] == labels


@pytest.mark.parametrize(
    "text,day",
    [
        ("Homework 1 due 14-Sep-2026", "2026-09-14"),
        ("Homework 1 due Sep-14", "2026-09-14"),
        ("Homework 1 due 10/16/26", "2026-10-16"),
    ],
)
def test_more_date_spellings_resolve(text, day) -> None:
    assert rows(text)[0][1] == day


def test_a_glued_five_digit_year_is_unresolved_not_silently_this_year() -> None:
    (item,) = items("Homework 1 due Sep 14, 20266")
    assert item.day is None and item.date_status == "needs_date"
    assert parse_date("10/16/26", None)[0] is None  # without a course year the two-digit year still needs review
    assert parse_date("10/16/31", 2026)[0] is None  # an implausible century/year is not guessed
    assert len(find_dates("Sep 14, 20266")) == 1


@pytest.mark.parametrize(
    "text",
    [
        "课程作业将于九月十四日截止。期末考试在十二月十五日举行。请按时提交作业和报告。",
        "Die Hausaufgabe ist am Montag fällig und die Abgabe ist online",
    ],
)
def test_language_hint_covers_cjk_and_german(text) -> None:
    assert language_note([Page(text)])


def test_english_text_gets_no_language_hint() -> None:
    assert language_note([Page("Homework 1 is due on Friday and the exam is in class.")]) is None


def test_a_huge_line_without_sentence_breaks_stays_fast() -> None:
    started = time.perf_counter()
    found = items("Quiz " * 4000 + "due Sep 14")
    assert time.perf_counter() - started < 5  # about 19 s before the lookback windows (#150)
    assert found


def test_a_huge_table_row_stays_fast() -> None:
    row = " | ".join(f"HW {i} | Sep {i % 28 + 1}" for i in range(1500))
    started = time.perf_counter()
    assert len(items(row)) == 1500
    assert time.perf_counter() - started < 10


def test_pasted_text_with_different_whitespace_is_recognised_as_already_imported(tmp_path) -> None:
    text = "Homework 1 due Sep 14, 2026\nQuiz 2 due Sep 21, 2026"
    with closing(Store(tmp_path / "s.sqlite3")) as store:
        course = Course.create("TEST 101", "Fall 2026", 2026, NY)
        store.add_course(course)
        first = import_text(store, course, text)
        variant = "Homework  1 due Sep 14, 2026\r\nQuiz 2 due   Sep 21, 2026\n\n"
        assert variant.encode() != pasted_identity(variant)
        script = Script([*variant.split("\n"), "."])
        shown: list[object] = []

        class Recording(Terminal):
            def show_import(self, source, known=None) -> None:
                shown.append((source.id, known.id if known else None))

        Recording(store, None, read=script.read, write=script.write).import_pasted(course)
        assert shown == [(first.id, first.id)]  # the same source, and the terminal knew it was already imported


@pytest.mark.parametrize(
    "text,titles",
    [
        ("Quiz A due Oct 5, 2026\nQuiz B due Oct 5, 2026\nQuiz C due Oct 12, 2026", ["Quiz A", "Quiz B", "Quiz C"]),
        ("Quiz A | Oct 5, 2026\nQuiz B | Oct 5, 2026", ["Quiz A", "Quiz B"]),
        ("Lab report B due Oct 5, 2026", ["Lab report B"]),
        ("Reflection A due Oct 6, 2026", ["Reflection A"]),
    ],
)
def test_single_letter_identifiers_are_part_of_the_title_and_are_not_merged(text, titles) -> None:
    assert [i.title for i in items(text)] == titles


def test_a_capital_letter_in_prose_after_a_work_noun_is_not_an_identifier() -> None:
    assert not items("Quiz A will cover chapters 1-3. I will grade it.")
    assert rows("Quiz due Oct 5, 2026. A student may retake it.")[0][0] == "Quiz"


def test_non_latin_words_before_the_noun_stay_in_the_title() -> None:
    assert rows("Café Résumé 日本語 project due Oct 5, 2026")[0][0] == "Café Résumé 日本語 project"
    assert rows("Étude report due Oct 5, 2026")[0][0] == "Étude report"
