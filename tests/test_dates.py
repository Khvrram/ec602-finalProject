"""Date formats shared by deadline and class extraction."""

import pytest

from syllabus_app.dates import DATE_PATTERN, parse_date


@pytest.mark.parametrize(
    "text,year,expected",
    [
        ("November 19, 2026", None, "2026-11-19"),
        ("2026-12-10", None, "2026-12-10"),
        ("11/20", 2026, "2026-11-20"),
        ("Dec 15, 3:00 pm", 2026, "2026-12-15"),
        ("Sept. 3rd", 2026, "2026-09-03"),
    ],
)
def test_explicit_dates(text: str, year: int | None, expected: str) -> None:
    match = DATE_PATTERN.search(text)
    assert match is not None
    assert parse_date(match.group(), year) == (expected, "")


@pytest.mark.parametrize(
    "text,note",
    [
        ("03/04/2026", "Ambiguous month/day order"),
        ("February 30, 2026", "Invalid date"),
        ("11/19/26", "Use a four-digit year"),
        ("November 19", "Missing year"),
    ],
)
def test_uncertain_dates_stay_unresolved(text: str, note: str) -> None:
    assert parse_date(text, None) == (None, note)


def test_leading_item_number_is_never_the_day() -> None:
    match = DATE_PATTERN.search("Quiz 1 Oct 5")
    assert match and match.group(0) == "Oct 5"
    assert parse_date("Oct 5", 2026) == ("2026-10-05", "")


def test_year_window_and_weekday_break_ties() -> None:
    day, note = parse_date("Feb 29, 2028", 2026)
    assert day is None and "range" in note
    day, _ = parse_date("12/8", 2026, weekday=1)
    assert day == "2026-12-08"


def test_times_inherit_suffix_and_handle_noon_and_invalid() -> None:
    from syllabus_app.dates import times

    assert times("11:00-12:15 pm")[:2] == ("11:00", "12:15")
    assert times("at noon")[0] == "12:00"
    assert times("at 1700")[0] == "17:00"
    assert times("at 25:00")[0] is None
