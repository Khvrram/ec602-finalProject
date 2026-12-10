"""Small RFC 5545 snapshot exporter; it never changes remote sync mappings."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
import html
import os
from pathlib import Path
import tempfile
from typing import Mapping
import unicodedata
from zoneinfo import ZoneInfo

from syllabus_app.domain import Course, WorkItem, eligible, event_payload
from syllabus_app.store import Store
from syllabus_app.sync import event_defaults


def escape(value: str) -> str:
    """RFC 5545 TEXT: no control characters except HTAB, so a bad value can never inject properties."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = "".join(c for c in value if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cf", "Cs"))
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


def fold(line: str) -> str:
    """Fold at 75 UTF-8 octets, never in the middle of a Unicode character."""
    chunks, current, size = [], "", 0
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 75:
            chunks.append(current)
            current, size = " ", 1
        current += char
        size += width
    return "\r\n".join([*chunks, current])


def utc(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("ICS timestamps require a time zone")
    return value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def export_calendar(store: Store, now: datetime) -> tuple[str, int]:
    result = build_calendar(store, now)
    return result.content, result.count


@dataclass(frozen=True)
class CalendarExport:
    content: str
    count: int
    skipped: tuple[str, ...] = ()


def offset_text(offset: timedelta) -> str:
    minutes = int(offset.total_seconds() // 60)
    sign = "-" if minutes < 0 else "+"
    return f"{sign}{abs(minutes) // 60:02d}{abs(minutes) % 60:02d}"


ZONE_MARGIN = timedelta(days=400)  # vtimezone() describes the zone from a year before the first day to a year after


def check_zone_span(day: date) -> None:
    """A timed event needs zone rules around its day; dates at the very ends of the calendar have none."""
    if day - date.min < ZONE_MARGIN or date.max - day < ZONE_MARGIN:
        raise ValueError("this date is too close to the calendar's first or last year to export with a time zone")


def vtimezone(name: str, first: date, last: date) -> list[str]:
    """A VTIMEZONE whose observances cover the exported dates, built from the IANA rules."""
    tz = ZoneInfo(name)
    cursor = datetime.combine(first - timedelta(days=370), time(), tzinfo=UTC)
    end = datetime.combine(last + timedelta(days=370), time(), tzinfo=UTC)

    def offset_at(moment: datetime) -> timedelta:
        return moment.astimezone(tz).utcoffset() or timedelta()

    def observance(kind: str, onset: datetime, before: timedelta, after: timedelta, label: str) -> list[str]:
        return [
            f"BEGIN:{kind}",
            "DTSTART:" + onset.strftime("%Y%m%dT%H%M%S"),
            f"TZOFFSETFROM:{offset_text(before)}",
            f"TZOFFSETTO:{offset_text(after)}",
            "TZNAME:" + escape(label),
            f"END:{kind}",
        ]

    current = offset_at(cursor)
    start_label = cursor.astimezone(tz).tzname() or name
    lines = [
        "BEGIN:VTIMEZONE",
        f"TZID:{name}",
        *observance("STANDARD", datetime(1970, 1, 1), current, current, start_label),
    ]
    while cursor < end:
        following = cursor + timedelta(days=1)
        if offset_at(following) != current:
            low, high = 0, 1440  # The offset changes within this day; narrow it to the minute.
            while high - low > 1:
                middle = (low + high) // 2
                low, high = (
                    (middle, high) if offset_at(cursor + timedelta(minutes=middle)) == current else (low, middle)
                )
            changed = cursor + timedelta(minutes=high)
            after = offset_at(changed)
            moved = changed.astimezone(tz)
            kind = "DAYLIGHT" if moved.dst() else "STANDARD"
            lines += observance(kind, (changed + current).replace(tzinfo=None), current, after, moved.tzname() or name)
            current = after
        cursor = following
    return [*lines, "END:VTIMEZONE"]


def event_lines(item: WorkItem, course: Course, stamp: str, names: Mapping[str, str]) -> list[str]:
    event = event_payload(item, course, source_names=names)
    lines = [
        "BEGIN:VEVENT",
        f"UID:{item.id}@syllabus-calendar.local",
        f"DTSTAMP:{stamp}",
        f"SEQUENCE:{item.revision}",
        "SUMMARY:" + escape(event["summary"]),
        "DESCRIPTION:" + escape(html.unescape(event["description"])),
        "CLASS:PRIVATE",
        "TRANSP:" + event_defaults(item, "")["transparency"].upper(),  # Same Busy/Free rule as Google.
        "PRIORITY:" + ("1" if item.important else "9"),
        "CATEGORIES:" + ",".join(escape(t) for t in (course.name, *item.tags)),
    ]
    for name, key in (("DTSTART", "start"), ("DTEND", "end")):
        part = event[key]
        if item.all_day:
            lines.append(f"{name};VALUE=DATE:{part['date'].replace('-', '')}")
        else:
            local = datetime.fromisoformat(part["dateTime"]).strftime("%Y%m%dT%H%M%S")
            lines.append(f"{name};TZID={course.timezone}:{local}")
    for reminder in event["reminders"]["overrides"]:
        # Relative to the start, so importers that ignore absolute alarms still honor it.
        lines += [
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            "DESCRIPTION:" + escape(event["summary"]),
            f"TRIGGER:{'-' if reminder['minutes'] else ''}PT{reminder['minutes']}M",
            "END:VALARM",
        ]
    lines.append("END:VEVENT")
    return lines


def exportable(store: Store) -> list[tuple[Course, WorkItem]]:
    """Confirmed dated work with its course; work of unreadable or deleted courses is left out."""
    courses = {c.id: c for c in store.courses()}
    return [(courses[i.course_id], i) for i in store.items() if eligible(i) and i.course_id in courses]


def course_counts(store: Store) -> list[tuple[Course, int]]:
    """How many events each course would contribute, for choosing what to export."""
    counts: dict[str, int] = {}
    for course, _ in exportable(store):
        counts[course.id] = counts.get(course.id, 0) + 1
    return [(c, counts[c.id]) for c in store.courses() if c.id in counts]


def build_calendar(store: Store, now: datetime, course_ids: set[str] | None = None) -> CalendarExport:
    """One unbuildable item is skipped and reported; it never aborts the export."""
    stamp = utc(now)
    events, skipped, days = [], [], []
    for course, item in exportable(store):
        if course_ids is not None and course.id not in course_ids:
            continue
        try:
            if not item.all_day and item.day:
                check_zone_span(date.fromisoformat(item.day))
            events.append((course, event_lines(item, course, stamp, store.source_names(item))))
            if not item.all_day and item.day:
                days.append((course.timezone, date.fromisoformat(item.day)))
        except (ValueError, OverflowError) as error:
            skipped.append(f"{item.title} ({item.day}): {error}")
    names = {c.name for c, _ in events}
    title = next(iter(names)) if len(names) == 1 else "Syllabus Calendar"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Syllabus Calendar//EN",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:" + escape(title),
    ]
    for zone_name in dict.fromkeys(z for z, _ in days):
        spans = [d for z, d in days if z == zone_name]
        lines += vtimezone(zone_name, min(spans), max(spans))
    for _, event in events:
        lines += event
    lines.append("END:VCALENDAR")
    return CalendarExport("\r\n".join(fold(line) for line in lines) + "\r\n", len(events), tuple(skipped))


def save_calendar(path: Path, content: str) -> None:
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
