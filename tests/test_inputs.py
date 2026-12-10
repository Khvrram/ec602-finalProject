"""Typed values are validated with messages that name the field and show an example (#104)."""

from datetime import date

import pytest

from syllabus_app.inputs import clean_title, parse_clock, parse_day, parse_reminder, parse_tags, parse_timezone


@pytest.mark.parametrize(
    "text,message",
    [
        ("2026-02-30", "Date 2026-02-30 does not exist; check the month and day (for example 2026-12-18)."),
        ("tomorrow", "Date must look like 2026-12-18 (year-month-day); you entered 'tomorrow'."),
        ("2026-13-45", "Date 2026-13-45 does not exist; check the month and day (for example 2026-12-18)."),
        ("10000-01-01", "Date must look like 2026-12-18 (year-month-day); you entered '10000-01-01'."),
        ("9999-01-01", "Date must be in a year no later than 9998 (for example 2026-12-18)."),
    ],
)
def test_bad_dates_name_the_field_and_show_an_example(text, message):
    with pytest.raises(ValueError) as error:
        parse_day(text)
    assert str(error.value) == message


def test_us_dates_are_accepted_and_labels_are_used():
    assert parse_day("12/18/2026") == date(2026, 12, 18) and parse_day(" 2026-1-5 ") == date(2026, 1, 5)
    with pytest.raises(ValueError, match="Week date must look like"):
        parse_day("next week", "Week date")


@pytest.mark.parametrize("text", ["25:00", "9", "12:60", "noon", "7:5"])
def test_bad_times(text):
    with pytest.raises(ValueError, match=r"Start time must look like 18:30 \(24-hour HH:MM\)"):
        parse_clock(text, "Start time")
    assert parse_clock("9:05") == "09:05"


def test_titles_tags_and_reminders():
    with pytest.raises(ValueError, match=r"Title must be 1-300 characters; you entered 10000\."):
        clean_title("x" * 10000)
    with pytest.raises(ValueError, match="Title cannot be empty"):
        clean_title("   ")
    assert parse_tags("a, b,, c,") == ("a", "b", "c") and parse_tags("-") == () and parse_tags("") == ()
    with pytest.raises(ValueError, match="Each tag must be 1-50 characters; you entered 60"):
        parse_tags("ok, " + "t" * 60)
    with pytest.raises(ValueError, match="Use at most 20 tags"):
        parse_tags(",".join(f"t{i}" for i in range(21)))
    assert parse_reminder("default") is None and parse_reminder("-1") == -1 and parse_reminder("60") == 60
    with pytest.raises(ValueError, match="Reminder must be 'default'"):
        parse_reminder("tomorrow")
    with pytest.raises(ValueError, match="Time zone must be an IANA name such as America/New_York"):
        parse_timezone("Mars/Base")
