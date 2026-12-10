"""Friendly parsers for typed values. Every message names the field and shows an example."""

from datetime import date, time
import re

from syllabus_app.domain import MAX_REMINDER_MINUTES, clean_text, local_instant, zone

US_DATE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
ISO_DATE = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
CLOCK = re.compile(r"(\d{1,2}):(\d{2})")


def parse_day(text: str, label: str = "Date", *, example: str = "2026-12-18") -> date:
    """Accept 2026-12-18 or 12/18/2026 (month first). Reject anything else with a specific reason."""
    value = text.strip()
    if us := US_DATE.fullmatch(value):
        year, month, day = int(us[3]), int(us[1]), int(us[2])
    elif iso := ISO_DATE.fullmatch(value):
        year, month, day = int(iso[1]), int(iso[2]), int(iso[3])
    else:
        raise ValueError(f"{label} must look like {example} (year-month-day); you entered '{value[:40]}'.")
    try:
        parsed = date(year, month, day)
    except ValueError:
        raise ValueError(f"{label} {value} does not exist; check the month and day (for example {example}).") from None
    if parsed.year > 9998:
        raise ValueError(f"{label} must be in a year no later than 9998 (for example {example}).")
    return parsed


def parse_day_text(text: str, label: str = "Date") -> str:
    return parse_day(text, label).isoformat()


def parse_clock(text: str, label: str = "Time") -> str:
    value = text.strip()
    match = CLOCK.fullmatch(value)
    if match and int(match[1]) < 24 and int(match[2]) < 60:
        return time(int(match[1]), int(match[2])).isoformat(timespec="minutes")
    raise ValueError(f"{label} must look like 18:30 (24-hour HH:MM); '{value[:20]}' is not a valid time.")


def check_wall_time(day: str, clock: str, timezone: str, label: str = "Time") -> str:
    """The clock time itself when it exists exactly once on that date in the zone; otherwise an error naming the
    field, so a daylight-saving gap or repeat is refused where it is typed instead of after the whole form."""
    try:
        local_instant(day, clock, timezone)
    except ValueError as error:
        raise ValueError(f"{label} {clock} on {day}: {error}. Choose a different time.") from None
    return clock


def clean_title(text: str, label: str = "Title", limit: int = 300) -> str:
    cleaned = " ".join("".join(c for c in text if c.isprintable() or c.isspace()).split())
    if not cleaned:
        raise ValueError(f"{label} cannot be empty; enter 1-{limit} characters.")
    if len(cleaned) > limit:
        raise ValueError(f"{label} must be 1-{limit} characters; you entered {len(cleaned)}.")
    return clean_text(cleaned, limit)


def parse_tags(text: str) -> tuple[str, ...]:
    """Comma-separated tags; empty fragments and '-' are ignored."""
    if text.strip() in {"", "-"}:
        return ()
    tags = []
    for fragment in text.split(","):
        if fragment.strip():
            tags.append(clean_title(fragment, "Each tag", 50))
    unique = tuple(dict.fromkeys(tags))
    if len(unique) > 20:
        raise ValueError(f"Use at most 20 tags; you entered {len(unique)}.")
    return unique


def parse_timezone(text: str, label: str = "Time zone") -> str:
    try:
        return zone(text.strip()).key
    except ValueError:
        raise ValueError(
            f"{label} must be an IANA name such as America/New_York; '{text.strip()[:40]}' was not found."
        ) from None


def parse_reminder(text: str) -> int | None:
    value = text.strip().lower()
    if value in {"default", ""}:
        return None
    try:
        minutes = int(value)
    except ValueError:
        minutes = None
    if minutes is None or not -1 <= minutes <= MAX_REMINDER_MINUTES:
        raise ValueError(
            f"Reminder must be 'default', -1 (off), or a whole number of minutes from 0 to {MAX_REMINDER_MINUTES}."
        )
    return minutes
