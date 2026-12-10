"""Small RFC 5545 snapshot exporter; it never changes remote sync mappings."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import html
import os
from pathlib import Path
import tempfile
from typing import Mapping
import unicodedata

from syllabus_app.domain import Course, WorkItem, day_start, eligible, event_payload
from syllabus_app.store import Store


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


def event_lines(item: WorkItem, course: Course, stamp: str, names: Mapping[str, str]) -> list[str]:
    event = event_payload(item, course, source_names=names)
    lines = ["BEGIN:VEVENT", f"UID:{item.id}@syllabus-calendar.local", f"DTSTAMP:{stamp}",
             f"SEQUENCE:{item.revision}", "SUMMARY:" + escape(event["summary"]),
             "DESCRIPTION:" + escape(html.unescape(event["description"])), "CLASS:PRIVATE", "TRANSP:TRANSPARENT",
             "PRIORITY:" + ("1" if item.important else "9"),
             "CATEGORIES:" + ",".join(escape(t) for t in (course.name, *item.tags))]
    for name, key in (("DTSTART", "start"), ("DTEND", "end")):
        part = event[key]
        lines.append(f"{name};VALUE=DATE:{part['date'].replace('-', '')}" if item.all_day else f"{name}:{utc(datetime.fromisoformat(part['dateTime']))}")
    for reminder in event["reminders"]["overrides"]:
        start = day_start(item.day or "", course.timezone) if item.all_day else datetime.fromisoformat(event["start"]["dateTime"])
        alarm = start.astimezone(UTC) - timedelta(minutes=reminder["minutes"])
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + escape(event["summary"]),
                  "TRIGGER;VALUE=DATE-TIME:" + utc(alarm), "END:VALARM"]
    lines.append("END:VEVENT")
    return lines


def build_calendar(store: Store, now: datetime) -> CalendarExport:
    """One unbuildable item is skipped and reported; it never aborts the export."""
    stamp = utc(now)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Syllabus Calendar//EN", "CALSCALE:GREGORIAN"]
    count, skipped = 0, []
    for item in store.items():
        if not eligible(item):
            continue
        try:
            lines += event_lines(item, store.course(item.course_id), stamp, store.source_names(item))
            count += 1
        except ValueError as error:
            skipped.append(f"{item.title} ({item.day}): {error}")
    lines.append("END:VCALENDAR")
    return CalendarExport("\r\n".join(fold(line) for line in lines) + "\r\n", count, tuple(skipped))


def save_calendar(path: Path, content: str) -> None:
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
