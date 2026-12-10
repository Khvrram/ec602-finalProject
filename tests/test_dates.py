"""Date formats shared by deadline and class extraction."""

import pytest

from syllabus_app.dates import DATE_PATTERN, parse_date


@pytest.mark.parametrize("text,year,expected", [
    ("November 19, 2026", None, "2026-11-19"),
    ("2026-12-10", None, "2026-12-10"),
    ("11/20", 2026, "2026-11-20"),
    ("Dec 15, 3:00 pm", 2026, "2026-12-15"),
    ("Sept. 3rd", 2026, "2026-09-03"),
])
def test_explicit_dates(text: str, year: int | None, expected: str) -> None:
    match = DATE_PATTERN.search(text)
    assert match is not None
    assert parse_date(match.group(), year) == (expected, "")


@pytest.mark.parametrize("text,note", [
    ("03/04/2026", "Ambiguous month/day order"),
    ("February 30, 2026", "Invalid date"),
    ("11/19/26", "Use a four-digit year"),
    ("November 19", "Missing year"),
])
def test_uncertain_dates_stay_unresolved(text: str, note: str) -> None:
    assert parse_date(text, None) == (None, note)
