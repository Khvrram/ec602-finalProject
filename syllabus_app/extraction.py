"""Conservative rule-based work extraction. Source prose is always inert data."""

from dataclasses import dataclass, replace
import re
import unicodedata

from syllabus_app.dates import DATE_PATTERN, parse_date
from syllabus_app.domain import Evidence, Kind, Page, WorkItem, clean_text, new_id


@dataclass(frozen=True)
class Extraction:
    items: tuple[WorkItem, ...]
    warnings: tuple[str, ...]


WORK = re.compile(r"\b(?:midterm(?: exam)?|final exam|exam|quiz|assignment|homeworks?|worksheet|report|presentations?|project|problem set)\b", re.I)
UNDATED = re.compile(
    r"\b(?:TBA|TBD|tomorrow|next|last week|final week|announced later|"
    r"to be (?:announced|determined)|(?:date|deadline)(?: is)? (?:pending|not yet (?:announced|set)))\b", re.I,
)
TIME = re.compile(r"\b(\d{1,2}):(\d{2})\s*([ap]\.?m\.?)?", re.I)
HOUR_TIME = re.compile(r"\b(\d{1,2})\s*([ap]\.?m\.?)\b", re.I)
HOUR_RANGE = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)?\s*[-–—]\s*(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)\b", re.I)
RANGE = re.compile(r"\s*(?:[-–—]|to)\s*(?:\d|[A-Za-z])", re.I)


def clock(hour: str, minute: str, suffix: str | None) -> str:
    h, m = int(hour), int(minute)
    if suffix:
        if not 1 <= h <= 12:
            raise ValueError("Invalid 12-hour time")
        h = h % 12 + (12 if suffix.lower().startswith("p") else 0)
    if h > 23 or m > 59:
        raise ValueError("Invalid time")
    return f"{h:02}:{m:02}"


def times(text: str) -> tuple[str | None, str | None, str]:
    hour_range = HOUR_RANGE.search(text)
    if hour_range:
        try:
            start = clock(hour_range[1], hour_range[2] or "0", hour_range[3] or hour_range[6])
            end = clock(hour_range[4], hour_range[5] or "0", hour_range[6])
            if end <= start:
                raise ValueError("Unclear or overnight time range; review manually")
            return start, end, ""
        except ValueError as error:
            return None, None, str(error)
    matches = list(TIME.finditer(text))
    if not matches:
        single = HOUR_TIME.search(text)
        if single:
            try:
                return clock(single[1], "0", single[2]), None, ""
            except ValueError as error:
                return None, None, str(error)
        return None, None, ""
    first = matches[0]
    second = matches[1] if len(matches) > 1 and re.fullmatch(
        r"\s*(?:[-–—]|to)\s*", text[first.end():matches[1].start()], re.I
    ) else None
    try:
        suffix = first[3] or (second[3] if second else None)
        start = clock(first[1], first[2], suffix)
        end = clock(second[1], second[2], second[3] or first[3]) if second else None
        if end and end <= start:
            raise ValueError("Unclear or overnight time range; review manually")
        return start, end, ""
    except ValueError as error:
        return None, None, str(error)


def title_and_kind(text: str) -> tuple[str, Kind] | None:
    match = WORK.search(text)
    if not match:
        return None
    word = match[0].lower()
    if word.startswith("midterm"):
        numbered = re.match(r"midterm(?: exam)?\s*#?\s*(\d+)\b(?=\s*(?:[:;—–-]|\b(?:on|due|date|TBA|TBD)\b|$))", text[match.start():], re.I)
        if numbered:
            return f"Midterm {numbered[1]}", "exam"
        return "Midterm exam", "exam"
    if word == "final exam":
        return "Final exam", "exam"
    kind: Kind = "exam" if word in ("exam", "quiz") else "assignment"
    fragment = text[match.start():]
    fragment = re.split(r"\b(?:is now due|is due|now due|due|date TBA|TBA|on|at)\b|[:.;]", fragment, maxsplit=1, flags=re.I)[0]
    date_match = DATE_PATTERN.search(fragment)
    if date_match:
        fragment = fragment[:date_match.start()]
    fragment = fragment.strip(" ,:|-–—")
    if not fragment:
        fragment = match[0]
    return clean_text(fragment[:200]), kind


def extract(pages: list[Page], course_id: str, source_id: str, year: int | None) -> Extraction:
    if year is not None and not 1 <= year <= 9998:
        raise ValueError("Course year must be between 1 and 9998")
    if not pages or not any(page.text.strip() for page in pages):
        raise ValueError("No readable text was found; try another file or add work manually")
    items: list[WorkItem] = []
    warnings: list[str] = []
    seen: dict[tuple[str, str | None, str | None, str | None, str, str], int] = {}
    if any(re.search(r"https?://|\b(?:brief posted later|linked assignments)\b", p.text, re.I) for p in pages):
        warnings.append("Snapshot only: linked pages and later announcements are not included. Import them separately or add work manually.")
    for page_number, page in enumerate(pages, 1):
        lines = [part for line in unicodedata.normalize("NFKC", page.text).splitlines()
                 for part in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line)]
        for number, raw in enumerate(lines):
            line = " ".join(raw.split())
            if not line or re.match(r"^(?:https?://|printed\b|page\s+\d)", line, re.I):
                continue
            # Keep the nearby continuation as evidence, but never borrow its date.
            context = " ".join(" ".join(lines[max(0, number-1):number+3]).split())[:1200]
            labels: list[tuple[str, Kind]] = []
            work = title_and_kind(line)
            if not work:
                continue
            if re.search(r"\bhomeworks?\b.*\b(?:\d+|three)\s+sets\b", line, re.I):
                labels = [("Homework sets", "group")]
            elif re.search(r"presentations?\s+and\s+(?:final\s+)?report", line, re.I):
                labels = [("Project presentation", "assignment"), ("Project final report", "assignment")]
            else:
                dates = list(DATE_PATTERN.finditer(line))
                # Exam schedule rows can have a date before the title. Generic
                # programming topic rows (e.g. 'assignment') require a due cue.
                explicit_work = work[1] == "exam" or bool(re.search(r"\bdue\b|\bdeadline\b", line, re.I))
                starts_work = bool(re.match(r"^(?:[-*•]\s*)?(?:(?:final|project)\s+)?(?:assignments?|homeworks?|worksheet|project|report|presentations?|quiz)\b", line, re.I))
                undated_cue = bool(UNDATED.search(line))
                if re.search(r"\b(?:brief posted later|with due dates|enough for|grading, exams|no exam|no quiz)\b", line, re.I):
                    continue
                if not ((dates and (explicit_work or starts_work)) or (undated_cue and (explicit_work or starts_work))):
                    continue
                labels = [work]
            # Only inspect the event's clause for a date/time. Do not use a
            # general class time before 'Final exam' in a combined sentence.
            event_text = line
            if work[0] == "Final exam":
                start_at = re.search(r"final exam", line, re.I)
                assert start_at is not None
                if not DATE_PATTERN.search(line[:start_at.start()]):
                    event_text = line[start_at.start():]
            matches = list(DATE_PATTERN.finditer(event_text))
            day = None
            start = end = None
            notes: list[str] = []
            inference = ""
            if matches:
                first = matches[0]
                day, note = parse_date(first[0], year)
                if len(matches) > 1 or RANGE.match(event_text[first.end():]):
                    day, note = None, "Multiple dates or a date range; review manually"
                if note:
                    notes.append(note)
                if day and not re.search(r"\d{4}", first[0]):
                    inference = f"Year {year} proposed from the selected course; confirm it"
                    notes.append(inference)
                start, end, time_note = times(event_text[first.end():])
                if time_note:
                    notes.append(time_note)
                    day = None
            else:
                notes.append("Needs date: no exact due date; relative wording is not resolved")
            uncertainty = "; ".join(notes)
            if page.ocr:
                notes.append("Check OCR text against the source")
            for title, kind in labels:
                # Equivalent dates and OCR routes identify the same proposal;
                # unresolved or conflicting dates/times still need separate review.
                raw_dates = " / ".join(m[0] for m in matches) if matches else event_text.casefold()
                key = (title.casefold(), day, start, end, "" if day else raw_dates, "" if day else uncertainty)
                evidence = Evidence(source_id, page_number, context, page.ocr, inference)
                if key in seen:
                    index = seen[key]
                    previous = items[index]
                    items[index] = replace(previous,
                        evidence=tuple(dict.fromkeys((*previous.evidence, evidence))),
                        warnings=tuple(dict.fromkeys((*previous.warnings, *notes))))
                    continue
                seen[key] = len(items)
                items.append(WorkItem(
                    new_id(), course_id, title, kind, day, start, end,
                    all_day=start is None, date_status="needs_review" if day else "needs_date",
                    evidence=(evidence,),
                    warnings=tuple(notes),
                ))
    if not any(item.day for item in items):
        warnings.append("No exact dated deadlines found. Review Needs dates, add manually, paste an update, or import later.")
    return Extraction(tuple(items), tuple(warnings))
