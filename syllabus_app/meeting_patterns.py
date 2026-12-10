"""Weekdays, class clock times and labeled weekly patterns found in one line of source text."""

from __future__ import annotations

from dataclasses import dataclass
import re

DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
ALIASES = {
    "m": 0,
    "mo": 0,
    "mon": 0,
    "monday": 0,
    "t": 1,
    "tu": 1,
    "tue": 1,
    "tues": 1,
    "tuesday": 1,
    "w": 2,
    "we": 2,
    "wed": 2,
    "weds": 2,
    "wednesday": 2,
    "r": 3,
    "th": 3,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "thursday": 3,
    "f": 4,
    "fr": 4,
    "fri": 4,
    "friday": 4,
    "sa": 5,
    "sat": 5,
    "saturday": 5,
    "su": 6,
    "sun": 6,
    "sunday": 6,
}
GROUPS = {
    "weekday": (0, 1, 2, 3, 4),
    "weekdays": (0, 1, 2, 3, 4),
    "daily": tuple(range(7)),
    "everyday": tuple(range(7)),
    "weekend": (5, 6),
    "weekends": (5, 6),
}
CODE_PART = re.compile(r"tu|th|sa|su|[mtwrf]")
RANGE_WORDS = re.compile(r"\s+(?:to|through|thru)\s+", re.I)

WORD_DAYS = r"(?:Mondays?|Tuesdays?|Wednesdays?|Thursdays?|Fridays?|Saturdays?|Sundays?|Mon|Tues?|Weds?|Wed|Thu(?:rs?)?|Fri|Sat|Sun)\.?"
CODE_DAYS = r"(?:Tu|Th|TU|TH|Sa|Su|[MTWRF])+"
DAY_ATOM = rf"(?:(?i:{WORD_DAYS})|{CODE_DAYS})"
RANGE_SEP = r"\s*(?:-|–|—|\bto\b|\bthrough\b|\bthru\b)\s*"
DAY_GROUP = rf"(?:(?i:weekdays?|daily|every\s?day|weekends?)|{DAY_ATOM}(?:{RANGE_SEP}{DAY_ATOM})*)"
DAY_LIST = re.compile(rf"(?<![\w-]){DAY_GROUP}(?:(?:\s*(?:,|/|&|\+|\band\b)\s*|\s+){DAY_GROUP})*(?![\w])")

AMPM = r"(?:[ap]\.?\s?m\.?|noon)"
TIME_RANGE = re.compile(
    rf"(?<![\w:./-])(?P<h1>\d{{1,2}})(?::(?P<m1>\d{{2}}))?\s*(?P<s1>{AMPM})?\s*(?:-|–|—|\bto\b|\buntil\b)\s*"
    rf"(?P<h2>\d{{1,2}})(?::(?P<m2>\d{{2}}))?\s*(?P<s2>{AMPM})?(?![\w:/-])",
    re.I,
)
TIME_SINGLE = re.compile(
    rf"(?<![\w:./-])(?P<h1>\d{{1,2}})(?::(?P<m1>\d{{2}})\s*(?P<s1>{AMPM})?|\s*(?P<s1b>{AMPM}))(?![\w:/-])", re.I
)

OFFICE = re.compile(
    r"\b(?:(?:office|student|TA|tutoring|help|consultation)\s*(?:hours?|sessions?)|appointments?)\b", re.I
)
WORKY = re.compile(
    r"\b(?:report|homework|hw|quiz|exam|assignment|project|due|submit|reading|response|problem|midterm|final)\b", re.I
)
NEGATIVE = re.compile(r"\b(?:no|not|cancel\w*|without)\b", re.I)
KINDS = {
    "lecture": "Lecture",
    "lec": "Lecture",
    "lab": "Lab",
    "laboratory": "Lab",
    "recitation": "Recitation",
    "discussion": "Discussion",
    "disc": "Discussion",
    "seminar": "Seminar",
    "studio": "Studio",
    "tutorial": "Tutorial",
    "workshop": "Workshop",
}
CUES = "|".join(
    [
        *KINDS,
        "classes",
        "class",
        "course",
        "meetings?",
        "times?",
        "days?",
        "when",
        "sessions?",
        "sections?",
        "meets?",
        "schedule",
        "sched",
    ]
)
CUE_WORD = re.compile(rf"\b(?:{CUES})s?\b", re.I)
# "Lecture:", "Class Schedule -", "Section 01 meets", "The class meets", "Twenty-six meetings,"
LEAD = re.compile(
    rf"^\s*(?:(?:the|our|this)\s+)?(?P<head>(?:[\w-]+\s+)?(?:{CUES})s?\b[\w /.#-]{{0,28}}?)\s*"
    r"(?P<sep>:(?!\d)|,|\s-\s|\s–\s|\s—\s|\bmeets?\b|\bmeeting\b|\bis held\b|\bwill meet\b)\s*(?P<rest>.*)$",
    re.I,
)
BARE_LEAD = re.compile(
    rf"^\s*(?P<head>(?:{CUES})s?(?:\s+[A-Za-z]?\d+[A-Za-z]?)?(?:\s+(?:sessions?|meetings?|sections?))?)\s+(?P<rest>.*)$",
    re.I,
)
LABEL_ONLY = re.compile(rf"^\s*(?P<head>(?:{CUES})s?(?:\s+(?:times?|meetings?|schedule|sections?))?)\s*:?\s*$", re.I)
TRAILING_KIND = re.compile(rf"\b(?P<kind>{'|'.join(KINDS)})s?\s*$", re.I)


@dataclass(frozen=True)
class Slot:
    """Days with an optional clock range found in one piece of text."""

    weekdays: tuple[int, ...]
    start: str | None
    end: str | None
    note: str = ""


@dataclass(frozen=True)
class Found:
    kind: str  # "days" or "time"
    start: int
    end: int
    weekdays: tuple[int, ...] = ()
    clock: tuple[str | None, str | None, str] = (None, None, "")
    note: str = ""


def parse_weekdays(text: str) -> tuple[int, ...]:
    """Interpret only an entire weekday expression; R means Thursday, TR means T+R, M-F is Monday to Friday."""
    normalized = RANGE_WORDS.sub("-", re.sub(r"\bevery\b|\band\b", " ", text, flags=re.I))
    days: set[int] = set()
    for token in re.split(r"[\s,/&+]+", normalized.strip()):
        token = token.rstrip(".").lower()
        if token:
            days.update(token_days(token))
    if not days:
        raise ValueError("Supply at least one weekday")
    return tuple(sorted(days))


def token_days(token: str) -> tuple[int, ...]:
    if token in GROUPS:
        return GROUPS[token]
    if re.search(r"[-–—]", token):
        parts = [p for p in re.split(r"[-–—]", token) if p]
        singles = [one_day(p) for p in parts]
        if len(parts) == 2:
            first, last = singles
            if last < first:
                raise ValueError("A weekday range must run forward, for example Mon-Fri")
            return tuple(range(first, last + 1))
        return tuple(sorted(set(singles)))  # M-W-F lists each day
    if token.endswith("s") and token[:-1] in ALIASES:
        token = token[:-1]
    if token in ALIASES:
        return (ALIASES[token],)
    parts = CODE_PART.findall(token)
    if "".join(parts) != token:
        raise ValueError("Use weekday names or codes, for example Tuesday Thursday, T R, M-F, weekdays or MWF")
    return tuple(sorted({ALIASES[p] for p in parts}))


def one_day(part: str) -> int:
    part = part.rstrip("s") if part.rstrip("s") in ALIASES else part
    if part not in ALIASES:
        raise ValueError("Use weekday names or codes, for example Tuesday Thursday, T R, M-F, weekdays or MWF")
    return ALIASES[part]


def hour_clock(hour: str, minute: str | None, suffix: str | None) -> tuple[int, int, bool]:
    """Hour, minute and whether the hour was explicit about am/pm (or 24-hour style)."""
    h, m = int(hour), int(minute or 0)
    if m > 59:
        raise ValueError("Invalid clock time")
    if suffix:
        word = suffix.lower().replace(".", "").replace(" ", "")
        if word == "noon":
            return 12, m, True
        if not 1 <= h <= 12:
            raise ValueError("Invalid 12-hour time")
        return h % 12 + (12 if word.startswith("p") else 0), m, True
    if h > 23:
        raise ValueError("Invalid clock time")
    return h, m, h >= 13 or hour.startswith("0") or h == 0


def hour_choices(hour: int, explicit: bool) -> list[int]:
    """Possible 24-hour values of an hour: school-day readings of a bare 1-11 are am or pm."""
    return [hour] if explicit or hour == 12 or hour > 12 or hour == 0 else [hour, hour + 12]


def class_times(match: re.Match[str]) -> tuple[str | None, str | None, str]:
    """Resolve a class hour range, assuming school hours when am/pm is missing."""
    groups = match.groupdict()
    unclear = "Unclear class time range; check it against the source"
    try:
        h1, m1, explicit1 = hour_clock(groups["h1"], groups.get("m1"), groups.get("s1") or groups.get("s1b"))
        if groups.get("h2") is None:
            first = min(hour_choices(h1, explicit1), key=lambda h: abs(h - 13))  # 1-6 means afternoon
            return f"{first:02}:{m1:02}", None, ""
        h2, m2, explicit2 = hour_clock(groups["h2"], groups.get("m2"), groups.get("s2"))
    except ValueError as error:
        return None, None, str(error)
    if explicit1:
        start = h1 * 60 + m1
        ends = [h * 60 + m2 for h in hour_choices(h2, explicit2) if h * 60 + m2 > start]
        end = min(ends, default=0)
    elif explicit2:
        end = h2 * 60 + m2
        starts = [h * 60 + m1 for h in hour_choices(h1, False) if h * 60 + m1 < end]
        start = max(starts, default=end)
    else:
        start = min(hour_choices(h1, False), key=lambda h: abs(h - 13)) * 60 + m1
        ends = [h * 60 + m2 for h in hour_choices(h2, False) if h * 60 + m2 > start]
        end = min(ends, default=0)
    if end <= start or end - start > 8 * 60:
        return None, None, unclear
    return f"{start // 60:02}:{start % 60:02}", f"{end // 60:02}:{end % 60:02}", ""


def find_items(text: str) -> list[Found]:
    """Weekday groups and clock ranges in reading order; later matches inside earlier ones are dropped."""
    items: list[Found] = []
    taken: list[tuple[int, int]] = []

    def free(start: int, end: int) -> bool:
        return all(end <= a or start >= b for a, b in taken)

    for match in DAY_LIST.finditer(text):
        try:
            days = parse_weekdays(match[0])
        except ValueError:
            continue
        note = f"Weekday range expanded: {match[0]}" if re.search(r"[-–—]|\bthrough\b|\bto\b", match[0], re.I) else ""
        items.append(Found("days", match.start(), match.end(), days, note=note))
        taken.append(match.span())
    for pattern in (TIME_RANGE, TIME_SINGLE):
        for match in pattern.finditer(text):
            if not free(*match.span()):
                continue
            start, end, note = class_times(match)
            items.append(Found("time", match.start(), match.end(), clock=(start, end, note)))
            taken.append(match.span())
    return sorted(items, key=lambda item: item.start)


def pair_slots(items: list[Found]) -> tuple[list[Slot], tuple[int, ...]]:
    """Pair weekday groups with the clock range beside them (either order); return leftover days."""
    slots: list[Slot] = []
    days: Found | None = None
    time: Found | None = None
    for item in items:
        if item.kind == "days":
            if time is not None:
                slots.append(Slot(item.weekdays, *time.clock[:2], note=time.clock[2] or item.note))
                time = None
            else:
                if days is not None:
                    slots.append(Slot(days.weekdays, None, None, days.note))
                days = item
        elif days is not None:
            slots.append(Slot(days.weekdays, *item.clock[:2], note=item.clock[2] or days.note))
            days = None
        else:
            time = item
    return slots, days.weekdays if days else ()


def slots_in(text: str) -> tuple[list[Slot], tuple[int, ...]]:
    return pair_slots(find_items(text))


def class_kind(head: str) -> str:
    """Pattern label from the words of a line's lead-in."""
    for word in re.findall(r"[A-Za-z]+", head.lower()):
        word = word.rstrip("s") if word.rstrip("s") in KINDS else word
        if word in KINDS:
            return KINDS[word]
    return "Class"


def split_lead(line: str) -> tuple[str, str] | None:
    """Return (label, remainder) when a line opens with a class/lecture/lab style label."""
    stripped = line.strip()
    for pattern in (LEAD, BARE_LEAD, LABEL_ONLY):
        match = pattern.match(stripped)
        if not match:
            continue
        head, rest = match["head"], match.groupdict().get("rest") or ""
        if WORKY.search(head) or OFFICE.search(head) or NEGATIVE.search(head) or not CUE_WORD.search(head):
            continue
        if pattern is BARE_LEAD and not (
            DAY_LIST.match(rest)
            or TIME_RANGE.match(rest)
            or TIME_SINGLE.match(rest)
            or re.match(r"(?:every|on|from|at)\b", rest, re.I)
            or not rest.strip()
        ):
            continue
        return class_kind(head), rest
    return None


KIND_THEN_DAYS = re.compile(rf"\b(?P<kind>{'|'.join(KINDS)})s?\b[\s:]*", re.I)


def split_by_kind(text: str, label: str) -> list[tuple[str, str]]:
    """Cut "MWF 13:00-13:50, Lab Th 14:00-16:50" into (label, text) pieces at a kind word followed by days.

    The first piece keeps `label` (the line's own lead-in); each later piece is named by its own kind word.
    """
    pieces: list[tuple[str, str]] = []
    start = 0
    current = label
    for match in KIND_THEN_DAYS.finditer(text):
        if match.start() == 0 or not DAY_LIST.match(text, match.end()):
            continue
        pieces.append((current, text[start : match.start()]))
        start, current = match.end(), class_kind(match["kind"])
    pieces.append((current, text[start:]))
    return [(name, piece) for name, piece in pieces if piece.strip()] or [(label, text)]
