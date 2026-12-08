"""Small RFC 5545 snapshot exporter; it never changes remote sync mappings."""

from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import tempfile

from syllabus_app.domain import eligible, event_payload, local_instant
from syllabus_app.store import Store


def escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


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
    stamp = utc(now)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Syllabus Calendar//EN", "CALSCALE:GREGORIAN"]
    count = 0
    for item in store.items():
        if not eligible(item):
            continue
        course = store.course(item.course_id)
        event = event_payload(item, course)
        lines += ["BEGIN:VEVENT", f"UID:{item.id}@syllabus-calendar.local", f"DTSTAMP:{stamp}",
                  f"SEQUENCE:{item.revision}", "SUMMARY:" + escape(event["summary"]),
                  "DESCRIPTION:" + escape(event["description"]), "CLASS:PRIVATE", "TRANSP:TRANSPARENT",
                  "PRIORITY:" + ("1" if item.important else "9"),
                  "CATEGORIES:" + ",".join(escape(t) for t in (course.name, *item.tags))]
        for name, key in (("DTSTART", "start"), ("DTEND", "end")):
            part = event[key]
            lines.append(f"{name};VALUE=DATE:{part['date'].replace('-', '')}" if item.all_day else f"{name}:{utc(datetime.fromisoformat(part['dateTime']))}")
        for reminder in event["reminders"]["overrides"]:
            assert item.day is not None
            start = local_instant(item.day, "00:00", course.timezone) if item.all_day else datetime.fromisoformat(event["start"]["dateTime"])
            alarm = start.astimezone(UTC) - timedelta(minutes=reminder["minutes"])
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + escape(event["summary"]),
                      "TRIGGER;VALUE=DATE-TIME:" + utc(alarm), "END:VALARM"]
        lines.append("END:VEVENT")
        count += 1
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(line) for line in lines) + "\r\n", count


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
