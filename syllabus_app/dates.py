"""Parse explicit syllabus dates and clock times without guessing ambiguous values."""

from dataclasses import dataclass
import re
from datetime import date

MONTHS = "January February March April May June July August September October November December".split()
MONTH_NAMES = "|".join(MONTHS + [month[:3] for month in MONTHS] + ["Sept"])
WEEKDAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
WEEKDAY_PATTERN = re.compile(
    r"(?<![A-Za-z])(Mon(?:day)?|Tue(?:s|sday)?|Wed(?:nesday)?|Thu(?:rs?|rsday)?|Fri(?:day)?|Sat(?:urday)?"
    r"|Sun(?:day)?)(?![A-Za-z])\.?",
    re.IGNORECASE,
)
_DAY = r"(?<!\d)\d{1,2}(?:st|nd|rd|th)?(?!\d)"
_YEAR = r"(?:,\s*|\s+)\d{4}(?!\d)(?!:\d)"
# A leading item number ("Quiz 1 Oct 5") is never the day: when a day-first reading would be
# followed by another day number, only the month-first reading ("Oct 5") is accepted.
_NOT_FOLLOWED_BY_DAY = r"(?!\s*,?\s*\d{1,2}(?![\d:]|\.\d|\s*[ap]\.?m\b))"
DATE_PATTERN = re.compile(
    r"(?<![\w/.-])(?:"
    r"\d{4}-\d{1,2}-\d{1,2}(?=T\d{2}:\d{2}|(?![\w/]))|"
    r"\d{4}[/.]\d{1,2}[/.]\d{1,2}(?![\w/])|"
    rf"{_DAY}-(?:{MONTH_NAMES})-\d{{4}}(?!\d)|"
    rf"(?:{MONTH_NAMES})-{_DAY}(?:-\d{{4}}(?!\d))?|"
    # A glued five-digit "year" ("Sep 14, 20266") is part of the date so it cannot be silently read as this year.
    rf"(?:{MONTH_NAMES})\.?\s+{_DAY}(?:{_YEAR}|,\s*\d{{5,}}(?!\d))?|"
    rf"{_DAY}\s+(?:of\s+)?(?:{MONTH_NAMES})\.?(?:{_YEAR})?(?![A-Za-z]){_NOT_FOLLOWED_BY_DAY}|"
    r"\d{1,2}([/.-])\d{1,2}\1(?:\d{4}|\d{2})(?![\w/])|"
    r"\d{1,2}/\d{1,2}(?![\w/]))",
    re.IGNORECASE,
)
YEAR_AT_END = re.compile(r"[,\s]\s*(\d{4})$")


def _validate_year(value: int, year: int | None, window: tuple[int, int] | None) -> str:
    """Return a reason the explicit year is implausible, or an empty string."""
    low, high = window or ((year - 1, year + 1) if year is not None else (1900, 2200))
    if low <= value <= high:
        return ""
    return f"Year {value} is outside the expected range {low}-{high}; check it"


def weekday_number(name: str) -> int | None:
    match = WEEKDAY_PATTERN.fullmatch(name.strip())
    if not match:
        return None
    prefix = str(match[1])[:3].lower()
    return [str(day)[:3].lower() for day in WEEKDAYS].index(prefix)


def _candidates(text: str, year: int | None) -> tuple[list[tuple[int, int, int]], str, bool]:
    """Return possible (year, month, day) values, an early error, and whether the year was given."""
    iso = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:T.*)?", text)
    if iso:
        return [(int(iso[1]), int(iso[2]), int(iso[3]))], "", True
    text = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text, flags=re.IGNORECASE)
    text = re.sub(r"\bSept\b", "Sep", text, flags=re.IGNORECASE)
    text = re.sub(r"^the\s+|\bof\s+", "", text.strip(), flags=re.IGNORECASE)
    if re.search(rf"(?:{MONTH_NAMES})-|-(?:{MONTH_NAMES})", text, re.IGNORECASE):
        text = re.sub(r"(?<=\w)-(?=\w)", " ", text)  # "14-Sep-2026", "Sep-14"
    text = " ".join(text.replace(",", " ").replace(".", " ").split()) if not re.search(r"\d[./-]\d", text) else text
    numeric = re.fullmatch(r"(\d{1,2})([/.-])(\d{1,2})(?:\2(\d{2,4}))?", text)
    if numeric:
        first, second, given = int(numeric[1]), int(numeric[3]), numeric[4]
        if given is not None and len(given) == 2 and numeric[2] == "/" and year is not None:
            if abs(2000 + int(given) - year) <= 1:  # "10/16/26" in a 2026 course is 2026
                given = str(2000 + int(given))
        if given is not None and len(given) != 4:
            return [], "Use a four-digit year", True
        value = int(given) if given else year
        if value is None:
            return [], "Missing year", False
        return [(value, first, second), (value, second, first)], "", given is not None
    tokens = text.split()
    months: dict[str, int] = {str(name).lower(): number for number, name in enumerate(MONTHS, 1)}
    months |= {str(name)[:3].lower(): number for number, name in enumerate(MONTHS, 1)}
    month = day = given = None
    for token in tokens:
        if token.lower() in months:
            month = months[token.lower()]
        elif re.fullmatch(r"\d{4}", token):
            given = int(token)
        elif re.fullmatch(r"\d{1,2}", token) and day is None:
            day = int(token)
        else:
            return [], "Invalid date", False
    if month is None or day is None:
        return [], "Invalid date", False
    value = given if given is not None else year
    if value is None:
        return [], "Missing year", False
    return [(value, month, day)], "", given is not None


def parse_date(
    text: str, year: int | None, weekday: int | None = None, window: tuple[int, int] | None = None
) -> tuple[str | None, str]:
    """Return an ISO date and an optional inference note, or None and why it needs review.

    A stated weekday breaks an ambiguous month/day order and is cross-checked otherwise.
    Explicit four-digit years must be plausible for the course (`window`, default year +-1).
    """
    possible, error, explicit = _candidates(text, year)
    if error:
        return None, error
    found: dict[date, None] = {}
    for y, m, d in possible:
        try:
            found[date(y, m, d)] = None
        except ValueError:
            continue
    if not found:
        return None, "Invalid date"
    if explicit:
        reason = _validate_year(next(iter(found)).year, year, window)
        if reason:
            return None, reason
    options = list(found)
    if len(options) > 1 and weekday is not None:
        matching = [d for d in options if d.weekday() == weekday]
        if len(matching) == 1:
            chosen = matching[0]
            return chosen.isoformat(), (
                f"Month/day order read from the weekday {WEEKDAYS[weekday]}: {chosen:%B} {chosen.day}; confirm it"
            )
    if len(options) > 1:
        return None, "Ambiguous month/day order"
    chosen = options[0]
    if weekday is not None and chosen.weekday() != weekday:
        return chosen.isoformat(), (
            f"The weekday {WEEKDAYS[weekday]} does not match {chosen:%B} {chosen.day}, "
            f"{chosen.year} (a {WEEKDAYS[chosen.weekday()]}); check the date"
        )
    return chosen.isoformat(), ""


def date_options(text: str, year: int | None) -> list[date]:
    """Every valid calendar reading of an explicit date text (two for an ambiguous m/d)."""
    possible, error, _ = _candidates(text, year)
    found: dict[date, None] = {}
    for y, m, d in [] if error else possible:
        try:
            found[date(y, m, d)] = None
        except ValueError:
            continue
    return list(found)


_SLASH = re.compile(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?")


def slash_reading(text: str) -> str:
    """Return "md" or "dm" when a slash date can only be read one way (9/25, 25/9), else an empty string."""
    match = _SLASH.fullmatch(text.strip())
    if not match:
        return ""
    first, second, given = int(match[1]), int(match[2]), int(match[3] or 2000)
    readings = []
    for order, month, day in (("md", first, second), ("dm", second, first)):
        try:
            date(given, month, day)
        except ValueError:
            continue
        readings.append(order)
    return readings[0] if len(readings) == 1 else ""


def slash_month_day(text: str, order: str) -> tuple[int, int, int | None] | None:
    """(month, day, explicit year) of a slash date read in the given order."""
    match = _SLASH.fullmatch(text.strip())
    if not match:
        return None
    first, second = int(match[1]), int(match[2])
    month, day = (first, second) if order == "md" else (second, first)
    return month, day, int(match[3]) if match[3] else None


@dataclass(frozen=True)
class DateMention:
    start: int
    end: int
    text: str
    weekday: int | None = None
    #: A four-digit number after "Oct 12," that is a plausible clock time (HHMM), not a year.
    time_year: str = ""


def _weekday_around(text: str, start: int, end: int) -> int | None:
    before = re.search(
        r"(?:^|[\s(])" + WEEKDAY_PATTERN.pattern + r"[\s,.]*(?:the\s+)?$",
        text[max(0, start - 20) : start],
        re.IGNORECASE,
    )
    if before:
        return weekday_number(before[1])
    after = re.match(r"\s*[,(]?\s*" + WEEKDAY_PATTERN.pattern + r"\s*\)?", text[end:], re.IGNORECASE)
    return weekday_number(after[1]) if after else None


def find_dates(text: str, year: int | None = None) -> list[DateMention]:
    """All date mentions with spans and any adjacent weekday. A stray HHMM is split off as a time."""
    mentions: list[DateMention] = []
    for match in DATE_PATTERN.finditer(text):
        value, start, end = match[0], match.start(), match.end()
        time_year = ""
        tail = YEAR_AT_END.search(value)
        if tail and re.match(rf"(?:{MONTH_NAMES})", value, re.IGNORECASE):
            digits = tail[1]
            if not 1990 <= int(digits) <= 2100 and re.fullmatch(r"(?:[01]\d|2[0-3])[0-5]\d", digits):
                time_year = digits
                value = value[: tail.start()]
                end = start + len(value)
        mentions.append(DateMention(start, end, value, _weekday_around(text, start, end), time_year))
    return mentions


# --- Clock times -------------------------------------------------------------------------

_SUFFIX = r"(?:[ap]\.?\s?m\b\.?|noon)"
# "17h00" (French/Quebec style) reads as 24-hour time; "17:00Z" is the ISO form of UTC.
_ATOM = re.compile(
    rf"(?<![\w.:/])(?:(?P<word>noon|midnight)|(?P<h>\d{{1,2}})(?:(?P<sep>[:.]|(?<=\d\d)h)(?P<m>\d{{2}}))?"
    rf"(?:\s*(?P<s>{_SUFFIX}))?)(?:(?=(?-i:Z)(?!\w))|(?![\w:]))(?!\.\d)",
    re.IGNORECASE,
)
_HHMM = re.compile(r"(?<![\w.:/-])(?:at|by|@|from)\s+(?P<hhmm>(?:[01]?\d|2[0-3])[0-5]\d)(?![\w:]|\.\d)", re.IGNORECASE)
_SEPARATOR = re.compile(r"\s*(?:[-–—]|to|until|till|through)\s*", re.IGNORECASE)
_CUE_BEFORE = re.compile(r"(?:\b(?:at|by|from|@|before|after)\s*)$", re.IGNORECASE)
_NOT_A_TIME = re.compile(r"(?:%|\bpts?\b|\bpoints?\b|\bpercent\b|\bproblems?\b|\bpages?\b|\bweeks?\b)", re.IGNORECASE)


_PACIFIC = re.compile(r"(?-i:PT)\b")


@dataclass(frozen=True)
class TimeMention:
    start_pos: int
    end_pos: int
    start: str | None
    end: str | None
    note: str = ""
    error: str = ""
    cued: bool = False


def clock(hour: str, minute: str, suffix: str | None) -> str:
    h, m = int(hour), int(minute)
    if suffix:
        if not 1 <= h <= 12:
            raise ValueError("Invalid 12-hour time")
        h = h % 12 + (12 if suffix.lower().startswith("p") else 0)
    if h > 23 or m > 59:
        raise ValueError("Invalid time")
    return f"{h:02}:{m:02}"


@dataclass(frozen=True)
class _Atom:
    start_pos: int
    end_pos: int
    hour: int
    minute: int
    suffix: str
    word: str
    padded: bool  # written like "08:30" or "1700", which only reads as 24-hour time
    real: bool  # has minutes or a suffix or is a word, so it can stand alone as a time


def _atoms(text: str) -> list[_Atom]:
    result = []
    for match in _ATOM.finditer(text):
        if match["word"]:
            result.append(_Atom(match.start(), match.end(), 0, 0, "", match["word"].lower(), False, True))
            continue
        suffix = (match["s"] or "").lower().replace(".", "").replace(" ", "")[:1]
        if match["s"] and match["s"].lower() == "noon":
            if match["h"] != "12":
                continue
            suffix = "p"
        tail = text[match.end() : match.end() + 12].lstrip()
        real = bool(match["m"] or suffix)
        cued = bool(_CUE_BEFORE.search(text[max(0, match.start() - 6) : match.start()]))
        # "17:00 PT" and "at 5 PT" give a Pacific zone, not points; "3 pts" still is not a time.
        pacific = (real or cued) and _PACIFIC.match(tail)
        if _NOT_A_TIME.match(tail) and not pacific:
            continue
        twenty_four = match["sep"] == "h"
        result.append(
            _Atom(
                match.start(),
                match.end(),
                int(match["h"]),
                int(match["m"] or 0),
                suffix,
                "",
                bool(match["m"]) and (twenty_four or (len(match["h"]) == 2 and match["h"].startswith("0"))),
                real,
            )
        )
    return result


def _assumed(hour: int) -> int:
    """No am/pm: 1-6 are read as afternoon, 7-11 as morning, 12 as noon; others are 24-hour."""
    return hour + 12 if 1 <= hour <= 6 else hour


def _atom_time(atom: _Atom) -> tuple[str, str]:
    """Return HH:MM and an assumption note for a single time."""
    if atom.word == "noon":
        return "12:00", ""
    if atom.word == "midnight":
        return "23:59", "Midnight read as the end of the day (23:59); check it"
    if atom.minute > 59 or atom.hour > 24 or (atom.hour == 24 and not atom.suffix):
        raise ValueError("Invalid time")
    if atom.suffix:
        return clock(str(atom.hour), str(atom.minute), atom.suffix + "m"), ""
    if atom.hour > 23:
        raise ValueError("Invalid time")
    if atom.padded or atom.hour == 0 or atom.hour >= 13:
        return f"{atom.hour:02}:{atom.minute:02}", ""
    hour = _assumed(atom.hour)
    return f"{hour:02}:{atom.minute:02}", "am/pm assumed: no am/pm was written; check the time"


def _range_time(first: _Atom, second: _Atom) -> tuple[str, str, str]:
    """Interpret A-B with suffix inheritance; raise ValueError when unclear."""
    for atom in (first, second):
        if atom.word == "midnight":
            raise ValueError("Unclear or overnight time range; review manually")
    if first.word or second.word:
        a, _ = _atom_time(first)
        b, _ = _atom_time(second)
        if b <= a:
            raise ValueError("Unclear or overnight time range; review manually")
        return a, b, ""
    note = ""
    suffix_a, suffix_b = first.suffix, second.suffix
    if suffix_b and not suffix_a and not first.padded and first.hour <= 12:
        # "11:00-12:15 pm" shares the closing suffix; a start that would be later than the end
        # is the morning only when the range closes in the noon hour.
        start = clock(str(first.hour), str(first.minute), suffix_b + "m")
        end = clock(str(second.hour), str(second.minute), suffix_b + "m")
        if start >= end and second.hour == 12 and suffix_b == "p":
            start = clock(str(first.hour), str(first.minute), "am")
    elif suffix_a and not suffix_b and second.hour <= 12 and not second.padded:
        start = clock(str(first.hour), str(first.minute), suffix_a + "m")
        end = clock(str(second.hour), str(second.minute), suffix_a + "m")
        if end <= start:
            end = clock(str(second.hour), str(second.minute), "pm" if suffix_a == "a" else "am")
    elif suffix_a and suffix_b:
        start = clock(str(first.hour), str(first.minute), suffix_a + "m")
        end = clock(str(second.hour), str(second.minute), suffix_b + "m")
    else:
        start, assumed_a = _atom_time(first)
        if second.padded or second.hour >= 13 or second.hour == 0:
            end = f"{second.hour:02}:{second.minute:02}"
        else:
            twelve = second.hour % 12
            end = min(
                (f"{h:02}:{second.minute:02}" for h in (twelve, twelve + 12) if f"{h:02}:{second.minute:02}" > start),
                default="",
            )
        note = (
            "am/pm assumed: no am/pm was written; check the times"
            if (assumed_a or not (first.padded or first.hour >= 13))
            else ""
        )
        if not end:
            raise ValueError("Unclear or overnight time range; review manually")
    if end <= start:
        raise ValueError("Unclear or overnight time range; review manually")
    return start, end, note


def find_times(text: str) -> list[TimeMention]:
    """Clock times/ranges in order, each with its span. Dates should be masked by the caller."""
    atoms = _atoms(text)
    mentions: list[TimeMention] = []
    index = 0
    while index < len(atoms):
        atom = atoms[index]
        cue = _CUE_BEFORE.search(text[max(0, atom.start_pos - 6) : atom.start_pos])
        following = atoms[index + 1] if index + 1 < len(atoms) else None
        if (
            following
            and _SEPARATOR.fullmatch(text[atom.end_pos : following.start_pos])
            and (atom.real or following.real or cue)
        ):
            try:
                start, end, note = _range_time(atom, following)
                mentions.append(TimeMention(atom.start_pos, following.end_pos, start, end, note, "", bool(cue)))
            except ValueError as error:
                mentions.append(TimeMention(atom.start_pos, following.end_pos, None, None, "", str(error), bool(cue)))
            index += 2
            continue
        index += 1
        if not (atom.real or cue):
            continue
        try:
            start, note = _atom_time(atom)
            mentions.append(TimeMention(atom.start_pos, atom.end_pos, start, None, note, "", bool(cue)))
        except ValueError as error:
            mentions.append(TimeMention(atom.start_pos, atom.end_pos, None, None, "", str(error), bool(cue)))
    for match in _HHMM.finditer(text):
        digits = match["hhmm"].rjust(4, "0")
        start_pos = match.start("hhmm")
        mentions.append(TimeMention(start_pos, match.end("hhmm"), f"{digits[:2]}:{digits[2:]}", None, "", "", True))
    return sorted(_dedupe(mentions), key=lambda m: m.start_pos)


def _dedupe(mentions: list[TimeMention]) -> list[TimeMention]:
    kept: list[TimeMention] = []
    for mention in sorted(mentions, key=lambda m: (m.start_pos, -(m.end_pos - m.start_pos))):
        if not any(k.start_pos <= mention.start_pos < k.end_pos for k in kept):
            kept.append(mention)
    return kept


def times(text: str) -> tuple[str | None, str | None, str]:
    """First clock time or range in `text`: (start, end, note).

    `note` is an error when start is None, otherwise an inference to show the user
    (for example that am/pm was assumed).
    """
    found = find_times(text)
    if not found:
        return None, None, ""
    first = found[0]
    return first.start, first.end, first.error or first.note
