"""Conservative class schedule proposals and bounded, side-effect-free expansion."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
import re
from typing import Any
import unicodedata

from syllabus_calendar import DATE_PATTERN, parse_date
from syllabus_app.domain import Course, Evidence, WorkItem, confirm, new_id
from syllabus_app.extraction import Page, times

DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
ALIASES = {
    "m": 0, "mo": 0, "mon": 0, "monday": 0,
    "t": 1, "tu": 1, "tue": 1, "tues": 1, "tuesday": 1,
    "w": 2, "we": 2, "wed": 2, "wednesday": 2,
    "r": 3, "th": 3, "thu": 3, "thur": 3, "thurs": 3, "thursday": 3,
    "f": 4, "fr": 4, "fri": 4, "friday": 4,
    "sa": 5, "sat": 5, "saturday": 5, "su": 6, "sun": 6, "sunday": 6,
}
WORD_DAYS = r"(?:Mondays?|Tuesdays?|Wednesdays?|Thursdays?|Fridays?|Saturdays?|Sundays?|Mon|Tues?|Wed|Thu(?:rs?)?|Fri|Sat|Sun)"
CODE_DAYS = r"(?:TuTh|TTh|MWF|MW|TR|[MTWRF]|Tu|Th|Sa|Su)"
DAY_TOKEN = rf"(?:(?i:{WORD_DAYS})|{CODE_DAYS})"
DAY_SEQUENCE = re.compile(rf"(?<!\w){DAY_TOKEN}(?:(?:\s*(?:,|/|&|\+|\band\b)\s*|\s+){DAY_TOKEN})*(?!\w)")
CLASS = re.compile(rf"^(?:lectures?(?:\s+(?:times?|meetings?))?|class(?:es)?(?:\s+(?:meetings?|times?|meets))?|course meetings?|meeting times?|(?:[\w-]+\s+)?meetings)\s*[:,]?\s*(?:\b(?:every|on)\b|(?={DAY_TOKEN}\b))", re.I)
OFFICE = re.compile(r"\b(?:(?:office|student|TA|tutoring|help|consultation)\s*(?:hours?|sessions?)|appointments?)\b", re.I)
SCHEDULE = re.compile(r"^(?:(?:tentative|course|class|lecture|weekly|semester)\s+)?schedule\b|\bdate\s*[| ]+\s*(?:day\s+)?(?:topic|lecture)\b", re.I)
STOP = re.compile(r"^(?:instructor|professor|teaching assistant|contact|email|grading|assignments?|exams?|textbooks?|references|policies|prerequisites|course description|learning outcomes)\b", re.I)
CANCEL = re.compile(r"\b(?:no class|no lecture|no meeting|cancel[el]?ed|holiday|recess|(?:spring|winter|fall|thanksgiving) break|instructor ill)\b", re.I)
EXAM = re.compile(r"\b(?:midterm|final exam|exam|quiz)\b", re.I)
DEADLINE = re.compile(r"\b(?:due|deadline|submit|hand in)\b", re.I)


def parse_weekdays(text: str) -> tuple[int, ...]:
    """Interpret only an entire weekday expression; R means Thursday, TR means T+R."""
    normalized = re.sub(r"\bevery\b|\band\b", " ", text, flags=re.I)
    tokens = re.split(r"[\s,/&+]+", normalized.strip())
    days: set[int] = set()
    for token in tokens:
        token = token.rstrip(".").lower()
        if not token:
            continue
        if token.endswith("s") and token[:-1] in ALIASES:
            token = token[:-1]
        if token in ALIASES:
            days.add(ALIASES[token])
            continue
        parts = re.findall(r"tu|th|sa|su|[mtwrf]", token)
        if "".join(parts) != token:
            raise ValueError("Use weekday names or codes, for example Tuesday Thursday, T R, T TR, or MWF")
        days.update(ALIASES[p] for p in parts)
    if not days:
        raise ValueError("Supply at least one weekday")
    return tuple(sorted(days))


@dataclass(frozen=True)
class MeetingPattern:
    label: str
    weekdays: tuple[int, ...]
    start: str | None
    end: str | None
    evidence: Evidence


@dataclass(frozen=True)
class DatedSession:
    day: str
    title: str
    start: str | None
    end: str | None
    evidence: Evidence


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
        return cls(data["source_id"], data["course_id"],
                   tuple(MeetingPattern(p["label"], tuple(p["weekdays"]), p["start"], p["end"], Evidence(**p["evidence"])) for p in data["patterns"]),
                   tuple(DatedSession(s["day"], s["title"], s["start"], s["end"], Evidence(**s["evidence"])) for s in data["sessions"]),
                   tuple(data["excluded"]), data["dated"], tuple(data["warnings"]))


def extract_meetings(pages: list[Page], course_id: str, source_id: str, year: int) -> MeetingProposal | None:
    """Require class context. Office-hour context cannot supply days or times."""
    patterns: list[MeetingPattern] = []
    sessions: list[DatedSession] = []
    excluded: set[str] = set()
    warnings: list[str] = []
    dated = False
    area = ""
    buffer: list[str] = []
    cancel_next = False
    for page_number, page in enumerate(pages, 1):
        for raw in unicodedata.normalize("NFKC", page.text).splitlines():
            # Semicolons and explicit office/class labels delimit mixed lines.
            parts = re.split(r";|(?i:(?=\b(?:office hours|student hours|TA hours|class times|lecture times)\b)|(?=\b(?:Lectures?|Class meetings)\s*:))", raw)
            for part in parts:
                line = " ".join(part.split()).strip(" |")
                if not line or re.search(r"https?://|^printed\b|^page\s+\d|^\d{1,2}/\d{1,2}/\d{2,4},?\s+\d{1,2}:\d{2}", line, re.I):
                    continue
                if OFFICE.search(line) or re.fullmatch(r"(?:Office|Student|TA)\s*:?", line, re.I):
                    area, buffer = "office", []
                    continue
                schedule_heading = SCHEDULE.search(line) and not re.search(r"assignment|office|exam", line, re.I)
                if area == "office" and not re.match(r"(?:class|course|lecture)\s+schedule\b", line, re.I):
                    schedule_heading = False
                if schedule_heading:
                    area, buffer = "schedule", []
                elif STOP.search(line):
                    area, buffer = "", []
                class_match = CLASS.search(line) or re.fullmatch(r"(?:Lectures?|Class(?: times| meetings)?|Meeting times)\s*:?", line, re.I)
                dates = list(DATE_PATTERN.finditer(line))
                if area == "schedule" and CANCEL.search(line) and not dates:
                    cancel_next = True
                    continue
                # The final-exam clause beside the general meeting header is not a schedule row.
                row = bool(dates and re.fullmatch(rf"\s*(?:\d+\s+)?(?:(?i:{WORD_DAYS})\s+)?", line[:dates[0].start()]))
                if area == "schedule" and dates and row:
                    # A real dated schedule blocks recurrence even when rows need correction.
                    if len(dates) != 1:
                        warnings.append("Multiple dates in a schedule row need manual review: " + line[:160])
                        dated = True
                        continue
                    match = dates[0]
                    day, note = parse_date(match[0], year)
                    title = line[match.end():].strip(" |:-")
                    if not title:
                        warnings.append("Date-only schedule row needs a topic/time check: " + line[:160])
                    if EXAM.search(title):
                        if day:
                            excluded.add(day)
                        cancel_next = False
                        continue
                    if DEADLINE.search(title):
                        # Homework-only rows are deadlines; they do not establish class sessions.
                        continue
                    dated = True
                    if not day:
                        warnings.append("Unresolved schedule date: " + line[:160] + "; " + note)
                        continue
                    canceled = cancel_next or bool(CANCEL.search(title))
                    cancel_next = False
                    if canceled:
                        excluded.add(day)
                        continue
                    start, end, time_note = times(title)
                    evidence = Evidence(source_id, page_number, line[:1200], page.ocr, note)
                    sessions.append(DatedSession(day, title[:180] or "Class session", start, end, evidence))
                    if time_note:
                        warnings.append(time_note + ": " + line[:160])
                elif class_match or area == "class":
                    previous_area = area
                    if class_match:
                        buffer = []
                    if area != "schedule":
                        area = "class"
                    buffer.append(re.split(r"\b(?:final exam|midterm|exam)\b", line, maxsplit=1, flags=re.I)[0])
                    buffer = buffer[-3:]
                    text = " ".join(buffer)
                    # Never borrow a time across a change of context/section.
                    day_match = DAY_SEQUENCE.search(text)
                    if day_match:
                        start, end, note = times(text[day_match.end():])
                        if start or len(buffer) == 3 or (start is None and re.search(r"\d.*[-–—].*\d", text)):
                            label = "Lecture" if re.search(r"lecture", text, re.I) else "Class"
                            pattern = MeetingPattern(label, parse_weekdays(day_match[0]), start, end,
                                                     Evidence(source_id, page_number, text[:1200], page.ocr, "Weekday notation: " + day_match[0]))
                            if not any((p.weekdays, p.start, p.end) == (pattern.weekdays, start, end) for p in patterns):
                                patterns.append(pattern)
                            if note or not (start and end):
                                warnings.append(note or "Class time needs an explicit start and end; correct it before adding meetings")
                            buffer = []
                            area = "schedule" if previous_area == "schedule" else ""
        # Finish a short, explicitly labeled day-only block without borrowing another page's times.
        if area == "class" and buffer:
            text = " ".join(buffer)
            if match := DAY_SEQUENCE.search(text):
                patterns.append(MeetingPattern("Class", parse_weekdays(match[0]), None, None,
                                               Evidence(source_id, page_number, text[:1200], page.ocr)))
                warnings.append("Missing class times; supply them during review")
            area, buffer = "", []
    if not patterns and not dated:
        return None
    return MeetingProposal(source_id, course_id, tuple(patterns), tuple(dict.fromkeys(sessions)),
                           tuple(sorted(excluded)), dated, tuple(dict.fromkeys(warnings)))


def expand_meetings(proposal: MeetingProposal, course: Course, weekdays: tuple[int, ...],
                    start: str, end: str, first: date, last: date, exclusions: set[str],
                    reminder: int = 15, pattern: MeetingPattern | None = None) -> tuple[WorkItem, ...]:
    """Generate a finite reviewed proposal; confirmation also validates DST/reminders."""
    if proposal.course_id != course.id:
        raise ValueError("Meeting proposal belongs to another course")
    if not 1 <= first.year <= last.year <= 9998 or last < first or (last - first).days > 370:
        raise ValueError("Choose an inclusive semester range of at most 371 days")
    if not weekdays or any(d not in range(7) for d in weekdays):
        raise ValueError("Confirm valid weekdays before generating meetings")
    for value in exclusions:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError("Use YYYY-MM-DD for each exclusion")
        if not first.isoformat() <= value <= last.isoformat():
            raise ValueError("Each extra exclusion must be within the confirmed semester")
    omitted = set(proposal.excluded) | exclusions
    items: list[WorkItem] = []
    if proposal.dated:
        sessions = proposal.sessions
    else:
        context = (pattern or proposal.patterns[0]).evidence
        sessions = tuple(DatedSession((first + timedelta(days=n)).isoformat(), "Class session", None, None, context)
                         for n in range((last - first).days + 1) if (first + timedelta(days=n)).weekday() in weekdays)
    seen: set[tuple[str, str, str]] = set()
    for session in sessions:
        if not first.isoformat() <= session.day <= last.isoformat() or session.day in omitted:
            continue
        begin, finish = session.start or start, session.end or end
        key = (session.day, begin, finish)
        if key in seen:
            continue
        seen.add(key)
        evidence = Evidence(proposal.source_id, session.evidence.page, session.evidence.context, session.evidence.ocr,
                            f"{session.evidence.inference}; user reviewed semester {first} through {last}, weekdays {weekdays}, times {start}-{end}, exclusions {', '.join(sorted(omitted)) or 'none'}")
        item = WorkItem(new_id(), course.id, "Class: " + session.title, kind="meeting", day=session.day,
                        start=begin, end=finish, all_day=False, date_status="needs_review",
                        reminder_minutes=reminder, evidence=(evidence,))
        confirm(item, course)  # Validate the exact eventual representation; return drafts for preview.
        items.append(item)
    return tuple(sorted(items, key=lambda item: (item.day or "", item.start or "")))
