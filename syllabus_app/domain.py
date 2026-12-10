"""Validated, immutable records and calendar-independent state transitions."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
from datetime import UTC, date, datetime, time, timedelta
import hashlib
import html
import json
import re
from typing import Any, Literal, Mapping
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from syllabus_app.legacy_zones import modern_zone

Kind = Literal["assignment", "exam", "other", "group", "meeting"]
DateStatus = Literal["needs_date", "needs_review", "resolved"]
ReviewStatus = Literal["draft", "confirmed", "removed"]
COLORS = {
    "1": "Lavender",
    "2": "Sage",
    "3": "Grape",
    "4": "Flamingo",
    "5": "Banana",
    "6": "Tangerine",
    "7": "Peacock",
    "8": "Graphite",
    "9": "Blueberry",
    "10": "Basil",
    "11": "Tomato",
}


CLASS_REMINDER_MINUTES = 15  # Class default; independent of the course's deadline reminder.
MAX_REMINDER_MINUTES = 40320  # Google's limit: four weeks.
MAX_SEMESTER_DAYS = 371


def required[T](value: T | None, what: str) -> T:
    """Runtime invariant that survives `python -O` (unlike assert)."""
    if value is None:
        raise ValueError(f"Missing {what}")
    return value


def new_id() -> str:
    return uuid4().hex


def check_id(value: str) -> None:
    try:
        canonical = UUID(value).hex == value
    except (ValueError, AttributeError) as error:
        raise ValueError("Invalid local identity") from error
    if not canonical:
        raise ValueError("Invalid local identity")


# ANSI/VT escape sequences (CSI, OSC, and two-character escapes) found in pasted or OCR text.
ANSI_SEQUENCE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?|[@-Z\\-_])")


def scrub(value: str) -> str:
    """Printable, single-spaced text: no escape sequences, controls, bidi marks or lone surrogates."""
    value = ANSI_SEQUENCE.sub(" ", value)
    return " ".join("".join(c for c in value if c.isprintable() or c.isspace()).split())


def clean_text(value: str, limit: int = 300) -> str:
    """Normalised text of 1 to `limit` characters; the caller must store the returned value."""
    value = scrub(value)
    if not value or len(value) > limit:
        raise ValueError(f"Enter between 1 and {limit} printable characters")
    return value


def known_fields(cls: type[Any], data: dict[str, Any]) -> dict[str, Any]:
    """Drop keys a newer build may have written; older records simply lack them."""
    names = {f.name for f in fields(cls)}
    return {key: value for key, value in data.items() if key in names}


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ValueError("Use an IANA time zone, for example America/New_York") from error


ZONE_AREAS = (
    "Africa",
    "America",
    "Antarctica",
    "Arctic",
    "Asia",
    "Atlantic",
    "Australia",
    "Europe",
    "Indian",
    "Pacific",
)
ZONE_HINT = "Use an Area/City IANA time zone such as America/New_York or Europe/London (or UTC); not EST or US/Eastern"


def canonical_zone(name: str) -> ZoneInfo:
    """A zone a student may choose: spelled exactly as IANA does, never a fixed-offset or legacy alias."""
    if name == "UTC":
        return zone(name)
    if name.partition("/")[0] in ZONE_AREAS and name in available_timezones():
        return zone(name)
    match = next(
        (z for z in available_timezones() if z.casefold() == name.casefold() and z.partition("/")[0] in ZONE_AREAS),
        None,
    )
    raise ValueError(ZONE_HINT + (f". Did you mean {match}?" if match else ""))


def local_instant(day: str, clock: str, timezone: str) -> datetime:
    """Reject nonexistent and ambiguous wall times; never silently choose a fold."""
    naive = datetime.combine(date.fromisoformat(day), time.fromisoformat(clock))
    tz = zone(timezone)
    first, second = naive.replace(tzinfo=tz, fold=0), naive.replace(tzinfo=tz, fold=1)
    try:
        roundtrip = first.astimezone(UTC).astimezone(tz).replace(tzinfo=None)
    except OverflowError as error:
        raise ValueError("This date is outside the supported time-zone conversion range") from error
    if roundtrip != naive:
        raise ValueError("This local time does not exist because of daylight saving time")
    if first.utcoffset() != second.utcoffset():
        raise ValueError("This local time is ambiguous because of daylight saving time")
    return first


def day_start(day: str, timezone: str) -> datetime:
    """First instant of a civil day, as Google resolves all-day anchors.

    Where local midnight is skipped (daylight saving gaps) the day begins when the clock
    jumps forward; where it repeats the earlier midnight is used.
    """
    tz = zone(timezone)
    naive = datetime.combine(date.fromisoformat(day), time())
    try:
        instant = naive.replace(tzinfo=tz).astimezone(UTC)
        if instant.astimezone(tz).replace(tzinfo=None) == naive:
            return naive.replace(tzinfo=tz)
        # Midnight does not exist: walk back to the transition that started the day.
        while (instant - timedelta(minutes=1)).astimezone(tz).date() == naive.date():
            instant -= timedelta(minutes=1)
        return instant.astimezone(tz)
    except OverflowError as error:
        raise ValueError("This date is outside the supported time-zone conversion range") from error


@dataclass(frozen=True)
class Course:
    id: str
    name: str
    term: str
    year: int
    timezone: str
    color: str
    point_minutes: int = 15
    timed_reminder_minutes: int = 1440
    all_day_reminders: bool = True
    deleted: bool = False  # Hidden from lists; its work is removed and Google events await approved Sync.

    def __post_init__(self) -> None:
        check_id(self.id)
        object.__setattr__(self, "name", clean_text(self.name, 100))
        object.__setattr__(self, "term", clean_text(self.term, 100))
        if not 1 <= self.year <= 9998:
            raise ValueError("Course year must be between 1 and 9998")
        canonical_zone(self.timezone)
        if self.color not in COLORS:
            raise ValueError("Select a course color from 1 through 11")
        if not 1 <= self.point_minutes <= 1440:
            raise ValueError("Point-deadline display must be 1–1440 minutes")
        if not -1 <= self.timed_reminder_minutes <= MAX_REMINDER_MINUTES:
            raise ValueError(f"Reminder must be off (-1) or 0–{MAX_REMINDER_MINUTES} minutes")

    @classmethod
    def create(cls, name: str, term: str, year: int, timezone: str) -> Course:
        name, term = clean_text(name, 100), clean_text(term, 100)
        color = str(int(hashlib.sha256(f"{name.casefold()}|{term}|{year}".encode()).hexdigest(), 16) % 11 + 1)
        return cls(new_id(), name, term, year, timezone, color)

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> Course:
        data = known_fields(cls, dict(data))  # Older records stored an unused color_override flag.
        if isinstance(data.get("timezone"), str) and (modern := modern_zone(data["timezone"])):
            data["timezone"] = modern[0]  # Older spellings (US/Eastern, EST) mean the same zone.
        return cls(**data)


@dataclass(frozen=True)
class Evidence:
    source_id: str
    page: int | None
    context: str
    ocr: bool = False
    inference: str = ""

    def __post_init__(self) -> None:
        check_id(self.source_id)
        object.__setattr__(self, "context", scrub(self.context))
        object.__setattr__(self, "inference", scrub(self.inference))
        if self.page is not None and self.page < 1:
            raise ValueError("Source pages start at 1")

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> Evidence:
        return cls(**known_fields(cls, data))


@dataclass(frozen=True)
class Source:
    id: str
    course_id: str
    digest: str
    name: str
    version: int
    page_ocr: tuple[bool, ...]
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        check_id(self.id)
        check_id(self.course_id)
        object.__setattr__(self, "name", clean_text(self.name))
        object.__setattr__(self, "warnings", tuple(scrub(w) for w in self.warnings))
        if len(self.digest) != 64 or any(c not in "0123456789abcdef" for c in self.digest):
            raise ValueError("Source content requires a SHA-256 fingerprint")
        if self.version < 1:
            raise ValueError("Source versions start at 1")

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> Source:
        data = dict(data)
        data["page_ocr"] = tuple(data["page_ocr"])  # An old "result" field is ignored: saved sources were read.
        data["warnings"] = tuple(data["warnings"])
        return cls(**known_fields(cls, data))


@dataclass(frozen=True)
class Page:
    text: str
    ocr: bool = False
    notes: tuple[str, ...] = ()  # Reader messages shown with the source, e.g. a skipped page
    uncertain: tuple[str, ...] = ()  # Whitespace-normalised OCR text boxes read with low confidence


@dataclass(frozen=True)
class MeetingPattern:
    label: str
    weekdays: tuple[int, ...]
    start: str | None
    end: str | None
    evidence: Evidence

    def __post_init__(self) -> None:
        object.__setattr__(self, "label", scrub(self.label))


@dataclass(frozen=True)
class DatedSession:
    day: str
    title: str
    start: str | None
    end: str | None
    evidence: Evidence

    def __post_init__(self) -> None:
        object.__setattr__(self, "title", scrub(self.title))


@dataclass(frozen=True)
class MeetingProposal:
    source_id: str
    course_id: str
    patterns: tuple[MeetingPattern, ...]
    sessions: tuple[DatedSession, ...]
    excluded: tuple[str, ...]
    dated: bool
    warnings: tuple[str, ...] = ()

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> MeetingProposal:
        return cls(
            data["source_id"],
            data["course_id"],
            tuple(
                MeetingPattern(
                    p["label"], tuple(p["weekdays"]), p["start"], p["end"], Evidence.from_data(p["evidence"])
                )
                for p in data["patterns"]
            ),
            tuple(
                DatedSession(s["day"], s["title"], s["start"], s["end"], Evidence.from_data(s["evidence"]))
                for s in data["sessions"]
            ),
            tuple(data["excluded"]),
            data["dated"],
            tuple(data["warnings"]),
        )


@dataclass(frozen=True)
class WorkItem:
    id: str
    course_id: str
    title: str
    kind: Kind = "assignment"
    day: str | None = None
    start: str | None = None
    end: str | None = None
    all_day: bool = True
    date_status: DateStatus = "needs_date"
    review_status: ReviewStatus = "draft"
    important: bool = False
    tags: tuple[str, ...] = ()
    done: bool = False
    reminder_minutes: int | None = None
    evidence: tuple[Evidence, ...] = ()
    warnings: tuple[str, ...] = ()
    revision: int = 1

    def __post_init__(self) -> None:
        check_id(self.id)
        check_id(self.course_id)
        object.__setattr__(self, "title", clean_text(self.title))
        object.__setattr__(self, "warnings", tuple(scrub(w) for w in self.warnings))
        if self.kind not in ("assignment", "exam", "other", "group", "meeting"):
            raise ValueError("Choose assignment, exam, other, group, or meeting")
        if self.date_status not in ("needs_date", "needs_review", "resolved"):
            raise ValueError("Invalid date status")
        if self.review_status not in ("draft", "confirmed", "removed") or self.revision < 1:
            raise ValueError("Invalid review state or revision")
        if self.day:
            parsed = date.fromisoformat(self.day)
            if parsed.isoformat() != self.day or parsed.year > 9998:
                raise ValueError("Use YYYY-MM-DD with a year no later than 9998")
        elif self.date_status == "resolved" or self.review_status == "confirmed":
            raise ValueError("An undated item cannot be resolved or confirmed")
        for value in (self.start, self.end):
            if value is not None:
                if len(value) != 5 or time.fromisoformat(value).isoformat(timespec="minutes") != value:
                    raise ValueError("Use HH:MM in 24-hour time")
        if self.all_day and (self.start or self.end):
            raise ValueError("All-day work cannot have start or end times")
        if not self.all_day and not self.start:
            raise ValueError("Timed work needs a start time")
        if self.end and self.start and self.end <= self.start:
            raise ValueError("End must be later on the same day; review overnight ranges manually")
        if self.review_status == "confirmed" and self.date_status != "resolved":
            raise ValueError("Resolve the date before confirming")
        if len(self.tags) > 20:
            raise ValueError("Use at most 20 tags")
        object.__setattr__(self, "tags", tuple(clean_text(tag, 50) for tag in self.tags))
        if self.reminder_minutes is not None and not -1 <= self.reminder_minutes <= MAX_REMINDER_MINUTES:
            raise ValueError(f"Reminder must be default, off (-1), or 0–{MAX_REMINDER_MINUTES} minutes")

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> WorkItem:
        data = dict(data)
        data["tags"] = tuple(data["tags"])
        data["warnings"] = tuple(data["warnings"])
        data["evidence"] = tuple(Evidence.from_data(e) for e in data["evidence"])
        return cls(**known_fields(cls, data))


def encode(record: Any) -> str:
    return json.dumps(asdict(record), ensure_ascii=False, sort_keys=True)


def revise(item: WorkItem, **changes: Any) -> WorkItem:
    if "id" in changes or "course_id" in changes or "revision" in changes:
        raise ValueError("Identity cannot be edited")
    changes.setdefault("review_status", "draft")
    return replace(item, **changes, revision=item.revision + 1)


def confirm(item: WorkItem, course: Course, calendar_timezone: str | None = None) -> WorkItem:
    if item.review_status == "removed" or not item.day:
        raise ValueError("Supply a date and review the representation before confirming")
    if item.course_id != course.id:
        raise ValueError("The work item belongs to another course")
    if item.kind == "meeting" and (not item.start or not item.end):
        raise ValueError("A class meeting needs an explicit start and end time")
    if item.start:
        local_instant(item.day, item.start, course.timezone)
        if item.end:
            local_instant(item.day, item.end, course.timezone)
    approved = revise(item, date_status="resolved", review_status="confirmed")
    # Validate the complete representation/reminder plan before saving approval.
    event_payload(approved, course, calendar_timezone)
    return approved


def approval_view(item: WorkItem, course: Course) -> Any:
    """What the student approves when confirming: timing and reminder, not labels or color."""
    try:
        payload = event_payload(item, course)
    except ValueError:
        return None
    return payload["start"], payload["end"], payload["reminders"]


def eligible(item: WorkItem) -> bool:
    return item.review_status == "confirmed" and item.date_status == "resolved" and item.day is not None


def reminders(item: WorkItem, course: Course, calendar_timezone: str | None = None) -> list[dict[str, Any]]:
    if item.done or not eligible(item) or item.reminder_minutes == -1:
        return []
    minutes = item.reminder_minutes
    if minutes is None:
        if item.all_day:
            if not course.all_day_reminders:
                return []
            try:
                previous = date.fromisoformat(required(item.day, "date")) - timedelta(days=1)
            except OverflowError as error:
                raise ValueError("A previous-day reminder is outside the supported date range") from error
            midnight = day_start(required(item.day, "date"), course.timezone)
            before = local_instant(previous.isoformat(), "09:00", course.timezone)
            minutes = int((midnight.astimezone(UTC) - before.astimezone(UTC)).total_seconds() / 60)
        else:
            minutes = CLASS_REMINDER_MINUTES if item.kind == "meeting" else course.timed_reminder_minutes
    if minutes == -1:
        return []
    if item.all_day and calendar_timezone and calendar_timezone != course.timezone:
        item_day = required(item.day, "date")
        course_midnight = day_start(item_day, course.timezone).astimezone(UTC)
        calendar_midnight = day_start(item_day, calendar_timezone).astimezone(UTC)
        minutes += int((calendar_midnight - course_midnight).total_seconds() / 60)
        if not 0 <= minutes <= MAX_REMINDER_MINUTES:
            raise ValueError(
                f"This all-day reminder falls outside Google's 0–{MAX_REMINDER_MINUTES} minute range in the selected calendar's time zone. Adjust the reminder or choose a matching calendar time zone."
            )
    return [{"method": "popup", "minutes": minutes}]


USER_SUPPLIED = "User supplied"


def description_evidence(item: WorkItem) -> list[Evidence]:
    """The original evidence plus the latest import and the latest correction; never the whole history."""
    entries = list(item.evidence)
    if not entries:
        return []
    chosen = [entries[0]]
    for found in (
        next((e for e in reversed(entries[1:]) if not e.context.startswith(USER_SUPPLIED)), None),
        next((e for e in reversed(entries[1:]) if e.context.startswith(USER_SUPPLIED)), None),
    ):
        if found is not None and found not in chosen:
            chosen.append(found)
    return chosen


def evidence_line(evidence: Evidence, names: Mapping[str, str]) -> str:
    context = evidence.context[:240].strip()
    if context.startswith(USER_SUPPLIED):
        return context
    where = names.get(evidence.source_id, "Source")
    return f"{where} p.{evidence.page}: {context}" if evidence.page else f"{where}: {context}"


def point_finish(instant: datetime, course: Course) -> tuple[datetime, int]:
    """End of a point deadline's display event and its minutes: the display length, never past midnight."""
    tz = zone(course.timezone)
    wanted = instant.astimezone(UTC) + timedelta(minutes=course.point_minutes)  # UTC: no wall-clock surprises
    midnight = day_start((instant.date() + timedelta(days=1)).isoformat(), course.timezone).astimezone(UTC)
    finish = min(wanted, midnight)
    return finish.astimezone(tz), round((finish - instant.astimezone(UTC)).total_seconds() / 60)


def event_payload(
    item: WorkItem, course: Course, calendar_timezone: str | None = None, source_names: Mapping[str, str] | None = None
) -> dict[str, Any]:
    """Reviewed event representation; all-day alarms account for the target zone."""
    if not eligible(item) or item.course_id != course.id:
        raise ValueError("Only confirmed, resolved work can be sent")
    day = required(item.day, "date")
    labels = f"[{course.name}] " + ("[Important] " if item.important else "") + ("[Done] " if item.done else "")
    description = [
        "Importance: " + ("Important" if item.important else "Not important"),
        "Status: " + ("Done" if item.done else "Not done"),
        "Tags: " + (", ".join(item.tags) or "none"),
    ]
    description += [evidence_line(e, source_names or {}) for e in description_evidence(item)]
    if item.all_day:
        start = {"date": day}
        end = {"date": (date.fromisoformat(day) + timedelta(days=1)).isoformat()}
    else:
        instant = local_instant(day, required(item.start, "start time"), course.timezone)
        finish, shown = (
            (local_instant(day, item.end, course.timezone), 0) if item.end else point_finish(instant, course)
        )
        start = {"dateTime": instant.isoformat(), "timeZone": course.timezone}
        end = {"dateTime": finish.isoformat(), "timeZone": course.timezone}
        if not item.end:
            description.append(
                f"Point deadline; calendar display duration: {course.point_minutes} minutes"
                if shown == course.point_minutes
                else f"Point deadline; calendar display ends at midnight ({shown} min)"
            )
    return {
        "summary": labels + item.title,
        # Google renders descriptions as HTML; imported text must display, never act as markup.
        "description": html.escape("\n".join(description), quote=False),
        "start": start,
        "end": end,
        "colorId": course.color,
        "reminders": {"useDefault": False, "overrides": reminders(item, course, calendar_timezone)},
        "extendedProperties": {"private": {"app": "syllabus-calendar", "item": item.id}},
    }
