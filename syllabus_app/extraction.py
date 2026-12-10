"""Conservative rule-based work extraction. Source prose is always inert data.

Design: every page is cleaned (textclean), split into clauses, and every work noun phrase
("Quiz 3", "Final project proposal") is paired with the date written in its own clause.
Nothing is guessed across clauses except table layouts that name their association, and any
association that is not clear stays a Needs-date item that keeps the source wording.
"""

from dataclasses import dataclass, field, replace
from datetime import date, datetime, time as clock_time, timedelta, timezone, tzinfo
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from syllabus_app import textclean
from syllabus_app.dates import (
    DateMention,
    MONTH_NAMES,
    MONTHS,
    TimeMention,
    WEEKDAY_PATTERN,
    clock,
    date_options,
    find_dates,
    find_times,
    parse_date,
    slash_month_day,
    slash_reading,
    times,
)
from syllabus_app.domain import Evidence, Kind, Page, WorkItem, new_id, required

__all__ = ["Extraction", "clock", "extract", "times"]


@dataclass(frozen=True)
class Extraction:
    items: tuple[WorkItem, ...]
    warnings: tuple[str, ...]


NEEDS_DATE = "Needs date: no exact due date; relative wording is not resolved"

# --- Vocabulary ------------------------------------------------------------------------

EXAM_NOUN = (
    r"(?:final\s+exam(?:ination)?s?|mid-?terms?(?:\s+exam(?:ination)?s?)?|exam(?:ination)?s?|"
    r"quiz(?:zes|es|s)?|tests?)"
)
GENERIC_NOUN = (
    r"(?:assignments?|homeworks?|hw|worksheets?|(?:lab\s+)?reports?|presentations?|projects?|problem\s+sets?|psets?|"
    r"essays?|papers?|labs?|(?:lab\s+|reading\s+|daily\s+|weekly\s+)?logs?(?!\s+(?:in|into|on|onto|out)\b)|"
    r"discussion\s+(?:posts?|boards?|responses?)|"
    r"reading\s+(?:responses?|assignments?|reflections?)|"
    r"response\s+papers?|case\s+stud(?:y|ies)|portfolios?|proposals?|milestones?|deliverables?|reflections?)"
)
WORK = re.compile(rf"(?<![A-Za-z])(?:{EXAM_NOUN}|{GENERIC_NOUN})(?![A-Za-z])", re.IGNORECASE)
STRONG = re.compile(rf"(?:final|{EXAM_NOUN})", re.IGNORECASE)
FINAL_LABEL = re.compile(
    r"(?<![A-Za-z])final(?![A-Za-z])(?!\s+(?:exam|project|report|paper|presentation|essay|grade|assessment|"
    r"portfolio|quiz|lab|review|submission|draft|version|deadline|week))",
    re.IGNORECASE,
)
MODIFIERS = {
    "pop",
    "extra",
    "credit",
    "make-up",
    "makeup",
    "mid-term",
    "final",
    "weekly",
    "online",
    "in-class",
    "take-home",
    "written",
    "oral",
    "group",
    "individual",
    "team",
    "reading",
    "capstone",
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "1st",
    "2nd",
    "3rd",
    "4th",
    "5th",
    "daily",
    "bonus",
    "programming",
    "design",
    "research",
    "writing",
}
STOPWORDS = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "of",
    "for",
    "to",
    "in",
    "on",
    "at",
    "by",
    "is",
    "are",
    "was",
    "were",
    "will",
    "be",
    "due",
    "submit",
    "submitted",
    "please",
    "see",
    "your",
    "each",
    "every",
    "all",
    "this",
    "that",
    "these",
    "those",
    "before",
    "after",
    "during",
    "until",
    "with",
    "from",
    "when",
    "if",
    "then",
    "also",
    "note",
    "reminder",
    "there",
    "here",
    "no",
    "not",
    "next",
    "last",
    "graded",
    "grading",
    "total",
    "class",
    "lecture",
    "read",
    "complete",
    "finish",
    "turn",
    "hand",
    "bring",
    "late",
    "any",
    "some",
    "other",
    "per",
    "as",
    "but",
    "so",
    "it",
    "its",
    "has",
    "have",
}
NEGATIVE_LEAD = {"practice", "sample", "mock", "old", "past", "previous", "prior", "late", "study", "review", "prep"}
EXCLUDED_TAIL = re.compile(
    r"\s+(?:review|reviews|prep|preparation|study|help|tutoring|practice|policy|policies|schedule|accommodations?|"
    r"guide|solutions?|link|links|hotline|information|info|format|rules|grading|grade|grades|weights?|logistics|"
    r"conflicts?|location|seating|instructions?|overview|requirements?|expectations?|teams?|archive|bank|answers?|"
    r"keys?|statistics|average|results?|scores?|regrades?|rubrics?|template|late|extensions?|portal|software|"
    r"platform|topics?|coverage|content|materials?|resources?|questions?|workshops?|"
    r"work\s+(?:days?|time|periods?|sessions?))(?![A-Za-z])",
    re.IGNORECASE,
)
EXCLUDED_TAIL_GENERIC = re.compile(r"\s+(?:sessions?|meetings?|hours?)(?![A-Za-z])", re.IGNORECASE)
COMPOUND_TAIL = re.compile(
    r"\s+(?:proposal|report|presentation|assignment|reflection|response|paper|milestone|retake|draft|post)s?"
    r"(?![A-Za-z])",
    re.IGNORECASE,
)
REFERENCE_BEFORE = re.compile(
    r"(?:\b(?:before|after|during|for|of|until|following|prior\s+to|from|on|in|to|about|covering|covers|cover|"
    r"toward|towards)\s+(?:the|each|every|your|a|an|this|that|these|those|all|any)\s+(?:\w+\s+){0,2}$)|"
    r"(?:\b(?:review|study|prep|preparation|practice|tutoring|help)\b[^.;:]{0,30}\b(?:for|before)\s+(?:\w+\s+){0,2}$)",
    re.IGNORECASE,
)
NEGATED = re.compile(
    r"\b(?:cancel+ed|canceled|rescinded|postponed|no\s+longer|not\s+(?:be\s+)?(?:held|given|due)|"
    r"there\s+(?:will\s+be|is|are)\s+no|waived|"
    r"no\s+(?:(?:final|mid-?term|more)\s+)?(?:exams?|quiz(?:zes)?|mid-?terms?|tests?|assignments?|homeworks?))\b",
    re.IGNORECASE,
)
EXAMPLE = re.compile(
    r"\b(?:for\s+(?:example|instance)|such\s+as|if\s+an?\s+\w+\s+(?:were|was)|suppose|hypothetical(?:ly)?|"
    r"you\s+would\s+submit|would\s+be\s+due)\b"
    r"|\be\.g\.?(?=\W|$)|\b(?:examples?|samples?|illustrations?)\s*:",
    re.IGNORECASE,
)
PRIOR = re.compile(
    r"\b(?:last|previous|prior)\s+(?:year|semester|term|fall|spring)\b|\bin\s+the\s+(?:old|previous)\s+syllabus\b",
    re.IGNORECASE,
)
TENTATIVE = re.compile(
    r"\b(?:tentative(?:ly)?|optional|extra[- ]credit|bonus|make-?up|subject\s+to\s+change|if\s+time\s+permits|"
    r"provisional|may\s+be\s+(?:moved|changed|rescheduled|held|given|offered|scheduled|adjusted))\b",
    re.IGNORECASE,
)
#: A dated item that also says it is still to be confirmed.
TO_CONFIRM = re.compile(r"\b(?:TBA|TBD|to\s+be\s+(?:announced|confirmed|determined))\b", re.IGNORECASE)
DUE_CUE = re.compile(
    r"\b(?:due(?!\s+dates?\b)|deadlines?|submit(?:ted)?|turn(?:ed)?\s+in|hand(?:ed)?\s+in|closes?|collected)\b",
    re.IGNORECASE,
)
UNDATED = re.compile(
    r"\b(?:TBA|TBD|announced\s+later|brief\s+posted\s+later|to\s+be\s+(?:announced|determined|posted)|"
    r"will\s+be\s+(?:announced|posted)(?:\s+later)?|"
    r"(?:date|deadline|time)(?:\s+is)?\s+(?:pending|not\s+yet\s+(?:announced|set))|"
    r"(?:last|final)\s+week\s+of\s+(?:instruction|the\s+(?:semester|term|course|quarter))|"
    r"end\s+of\s+(?:the\s+)?(?:semester|term|course|quarter))",
    re.IGNORECASE,
)
_DAYNAME = r"(?:Mon|Tues?|Wed(?:nes)?|Thu(?:rs?)?|Fri|Sat(?:ur)?|Sun)(?:day)?s?"
RELATIVE = re.compile(
    rf"\b(?:today|tonight|tomorrow|next\s+(?:week|class|lecture|session|{_DAYNAME})|this\s+(?:week|{_DAYNAME})|"
    rf"(?:on|every|each|every\s+other)\s+(?:the\s+)?{_DAYNAME}\b|weekly|each\s+week|"
    r"every\s+(?:week|other\s+week|class|lecture)|in\s+week\s+\d+|during\s+finals?\s+week|finals?\s+week|"
    r"before\s+class|the\s+day\s+of\s+the|\d+\s+weeks?\s+(?:before|after)|(?:before|after)\s+the\s+(?:midterm|final))",
    re.IGNORECASE,
)
_NUM = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
#: "one week after", "2 weeks from", "3 days before" directly in front of an anchor date.
OFFSET_BEFORE_DATE = re.compile(
    rf"\b(?P<n>{_NUM}|an?|the)\s+(?P<unit>day|week)s?\s+(?P<way>before|after|from|prior\s+to|following)\s+"
    r"(?:the\s+(?:date\s+of\s+)?)?$",
    re.IGNORECASE,
)
NUMBER_WORDS = dict(zip("one two three four five six seven eight nine ten eleven twelve".split(), range(1, 13)))
HW_COUNT = re.compile(
    rf"\b(?:homeworks?|hw|problem\s+sets?|psets?)\b[\s:(\-–—]*(?:will\s+be\s+)?{_NUM}\s+"
    r"(?:(?:problem|homework)\s+)?(?:sets?|assignments?|homeworks?)\b",
    re.IGNORECASE,
)
HW_COUNT_FIRST = re.compile(
    rf"\b{_NUM}\s+(?:graded\s+|weekly\s+|written\s+)?"
    r"(?:homeworks?(?:\s+(?:sets?|assignments?))?|(?:homework|problem)\s+(?:sets?|assignments?)|psets?)\b",
    re.IGNORECASE,
)
OTHER_COUNT = re.compile(
    rf"\b{_NUM}\s+(?:(?:in-class|graded|short|online|weekly|written)\s+)*"
    r"(quizzes|midterms|exams|tests|labs|essays|projects|assignments|presentations|worksheets)\b",
    re.IGNORECASE,
)
PRESENTATIONS_AND_REPORT = re.compile(r"presentations?\s+and\s+(?:final\s+)?report", re.IGNORECASE)
CUE_BEFORE_DATE = re.compile(
    r"\b(?:due|closes?|closing|deadline|by|until|no\s+later\s+than|before)[\s:,(-]*(?:on\s+|the\s+)?$", re.IGNORECASE
)
OPENING_BEFORE_DATE = re.compile(
    r"\b(?:available|opens?|opening|released?|posted|assigned|begins?|starts?|distributed|published|issued|"
    r"handed\s+out)\s+(?:on\s+|from\s+)?$",
    re.IGNORECASE,
)
WEEK_OF = re.compile(r"\bweek\s+(?:of|beginning|starting|ending)\s*$|\bby\s+the\s+week\s*$", re.IGNORECASE)
RANGE_BETWEEN = re.compile(r"\s*(?:[-–—]|to|through|thru|until)\s*", re.IGNORECASE)
RANGE_TO_DAY = re.compile(
    r"\s*(?:[-–—]|to|through|thru)\s*\d{1,2}(?:st|nd|rd|th)?(?![\d:]|\s*[ap]\.?m\b|\.\d|\s*(?:pts?|points?|%))",
    re.IGNORECASE,
)
ZONE_NAMES = (
    r"Pacific|Eastern|Central|Mountain|PST|PDT|EST|EDT|CST|CDT|MST|MDT|PT|ET|CT|MT|CEST|CET|EEST|EET|WEST|WET|"
    r"JST|KST|AEST|AEDT|NZST|NZDT|HKT|SGT|MSK|HST|AKST|AKDT|BST|IST|AST|GST|SST|CAT|EAT|WAT"
)
IANA_NAME = (
    r"(?:Africa|America|Antarctica|Asia|Atlantic|Australia|Europe|Indian|Pacific|Etc|US)/[A-Za-z_+-]+(?:/[A-Za-z_+-]+)?"
)
ZONE = re.compile(
    rf"\s*\(?(?P<i>{IANA_NAME})\)?"
    rf"|\s*\(?(?P<z>{ZONE_NAMES})\b\)?"
    r"|\s*\(?(?P<u>UTC|GMT)(?:\s*(?P<off>[+-]\d{1,2}(?::?\d{2})?))?\)?"
    r"|\s?(?P<zulu>Z)(?![\w-])"
)
UTC_OFFSET = re.compile(r"(?:UTC|GMT)\s*[+-]\d{1,2}(?::?\d{2})?")
TIME_LABEL = re.compile(
    r"\b(?:office|student\s+hours|TA|tutor\w*|lectures?|class(?:es)?|recitation|section|meets?|meeting|session|"
    r"hours|room|studio)\b",
    re.IGNORECASE,
)
DUE_TIME_BEFORE = re.compile(r"\b(?:due|deadline)\b[\s:]*(?:by|at|before)?\s*$", re.IGNORECASE)
DUE_TIME_LINE = re.compile(r"due\s+(?:by\s+|at\s+)?\d{1,2}(?::\d{2})?\s*(?:[ap]\.?m|:)", re.IGNORECASE)
DANGLING = re.compile(r"\b(?:due|on|by|at|before|until|from|is|are|the|a)\W*$", re.IGNORECASE)
ZONES = {
    "PT": "America/Los_Angeles",
    "PACIFIC": "America/Los_Angeles",
    "ET": "America/New_York",
    "EASTERN": "America/New_York",
    "CT": "America/Chicago",
    "CENTRAL": "America/Chicago",
    "MT": "America/Denver",
    "MOUNTAIN": "America/Denver",
}
FIXED_ZONES = {
    "PST": -8,
    "PDT": -7,
    "EST": -5,
    "EDT": -4,
    "CST": -6,
    "CDT": -5,
    "MST": -7,
    "MDT": -6,
    "CET": 1,
    "CEST": 2,
    "EET": 2,
    "EEST": 3,
    "WET": 0,
    "WEST": 1,
    "JST": 9,
    "KST": 9,
    "AEST": 10,
    "AEDT": 11,
    "NZST": 12,
    "NZDT": 13,
    "HKT": 8,
    "SGT": 8,
    "MSK": 3,
    "HST": -10,
    "AKST": -9,
    "AKDT": -8,
}
#: Abbreviations that name different zones in different countries; the time is kept and flagged.
AMBIGUOUS_ZONES = {
    "BST": "British or Bangladesh Summer Time",
    "IST": "India, Irish or Israel time",
    "AST": "Atlantic or Arabia time",
    "GST": "Gulf or South Georgia time",
    "SST": "Samoa or Singapore time",
    "CAT": "Central Africa Time or similar",
    "EAT": "East Africa Time or similar",
    "WAT": "West Africa Time or similar",
}
HEADER_PLURAL = re.compile(r"\s+dates\b", re.IGNORECASE)
NUMBER = re.compile(
    r"\s*(?:#\s*|no\.?\s*)?(?P<n>[A-Z]-?\d+(?:-[A-Za-z0-9]+)*|\d+(?:[A-Za-z]?(?:-[A-Za-z0-9]+)?)|II|III|IV|VI{0,3}|IX|"
    # "Quiz A due Oct 5": a lone capital letter names the quiz when a date, cue or punctuation follows it.
    rf"[A-HJ-UW-Z](?=\s*(?:[:;,.)|\-–—]|$|\s(?:due|by|on|at|\d|\(|(?:{MONTH_NAMES})\b)))"
    r")"
    r"(?![\w/]|:\d|\.\d)"
)
NAME_WORD = re.compile(r"\s+([A-Za-z][A-Za-z'-]{2,})(?!\w)")
NAME_STOP = STOPWORDS | {
    "such",
    "can",
    "may",
    "should",
    "must",
    "would",
    "could",
    "had",
    "covers",
    "includes",
    "consists",
    "counts",
    "worth",
    "accounts",
    "which",
    "where",
    "while",
    "about",
    "details",
    "date",
    "dates",
    "tba",
    "tbd",
    "pending",
    "deadline",
    "deadlines",
    "yet",
    "still",
    "soon",
}
NAMEABLE = re.compile(
    r"(?:assignment|homework|project|quiz|lab|paper|essay|report|worksheet|presentation)s?$", re.IGNORECASE
)
LIST_GAP = re.compile(r"\s*(?:,|and|&|/|or|\+|,\s*and)\s*", re.IGNORECASE)
SEPARATOR = re.compile(r"\s*(?:,|;|\band\b|&|/|\bplus\b)\s*", re.IGNORECASE)
SNAPSHOT_HINTS = re.compile(r"\b(?:brief posted later|linked assignments|jump to today)\b", re.IGNORECASE)
URL_FOOTER = re.compile(r"^\s*(?:https?://|www\.)\S+\s+\d{1,3}/\d{1,3}\s*$", re.IGNORECASE | re.MULTILINE)


# --- Mentions --------------------------------------------------------------------------


@dataclass(frozen=True)
class Mention:
    start: int
    end: int
    title: str
    kind: Kind
    strong: bool
    anchored: bool


def _mask(text: str, spans: list[tuple[int, int]]) -> str:
    chars = list(text)
    for start, end in spans:
        for index in range(max(0, start), min(end, len(chars))):
            chars[index] = " "
    return "".join(chars)


LEADING_VERBS = {
    "upload",
    "write",
    "send",
    "email",
    "print",
    "post",
    "prepare",
    "present",
    "give",
    "start",
    "do",
    "get",
}


def _is_title_word(low: str) -> bool:
    """A plain lowercase word (not a filler, verb or participle) that may open a work title."""
    stop = STOPWORDS | NAME_STOP | LEADING_VERBS
    return low.isalpha() and len(low) >= 3 and low not in stop and not re.search(r"(?:ed|ing|ly)$", low)


ANCHOR_WINDOW = 300  # characters of lead-in examined before a work phrase
LOOKBACK = 120  # characters of context before a work phrase that can change its meaning


def _modifier_start(text: str, start: int) -> tuple[int, bool]:
    """Extend a noun phrase left over adjacent modifiers; report a disqualifying lead word."""
    position = start
    for _ in range(3):
        offset = max(0, position - LOOKBACK)
        match = re.search(r"(?<!\S)([^\s,;:.()\[\]]+) $", text[offset:position])
        if not match:
            break
        word = match[1].strip("\"'“”‘’")
        low = word.lower()
        word_start = offset + match.start(1)
        if low in NEGATIVE_LEAD:
            return word_start, True
        capitalized = (
            (word[:1].isupper() or (word[:1].isalpha() and word[:1].lower() == word[:1].upper()))  # CJK has no case
            and low not in STOPWORDS
            and not re.search(r"(?:ed|ing|ly)$", low)
            and not WEEKDAY_PATTERN.fullmatch(word)
            and not re.search(r"\d", word)
            and not re.fullmatch(MONTH_NAMES, word.rstrip("."), re.IGNORECASE)
        )
        acronym = word.isupper() and 2 <= len(word) <= 6 and word.isalpha() and low not in STOPWORDS
        # "progress report due Jan 12": a lowercase first word of the clause belongs to the title.
        opening = word_start <= LOOKBACK and not text[:word_start].strip() and _is_title_word(low)
        if not (low in MODIFIERS or capitalized or acronym or opening) or WEEKDAY_PATTERN.fullmatch(word):
            break
        position = word_start
    return position, False


def _title_case(text: str) -> str:
    text = " ".join(text.split())
    if text.isupper() and len(re.sub(r"[^A-Za-z]", "", text)) > 3:
        text = text.capitalize()
    return text[:1].upper() + text[1:]


def _title(lead: str, noun: str, number: str | None, tail: str) -> str:
    low = noun.lower()
    if lead.strip() and not number:
        base = " ".join(noun.split())
    elif re.fullmatch(r"final(?:\s+exam(?:ination)?s?)?", low):
        base = "Final exam"
    elif low.startswith("mid") and number:
        base = "Midterm"
    elif re.fullmatch(r"midterms?(?:\s+exam(?:ination)?s?)?", low):
        base = "Midterm exam"
    elif re.fullmatch(r"mid-term(?:\s+exam(?:ination)?s?)?", low):
        base = "Mid-term exam" if "exam" in low else "Mid-term"
    else:
        base = " ".join(noun.split())
    parts = [lead.strip(), base + (f" {tail}" if tail else ""), number or ""]
    return _title_case(" ".join(part for part in parts if part))[:200]


def _final_labels(
    text: str, date_spans: list[tuple[int, int]], taken: list[tuple[int, int, str]]
) -> list[tuple[int, int, str]]:
    """A bare `Final:` label directly before a date names the final exam."""
    labels = []
    for match in FINAL_LABEL.finditer(text):
        after = re.match(r"\s*(?:\(\s*\d+(?:\.\d+)?\s*(?:%|points?|pts?)\s*\)\s*)?[:\-–—]?\s*", text[match.end() :])
        position = match.end() + (after.end() if after else 0)
        if any(start == position for start, _ in date_spans) and not any(s <= match.start() < e for s, e, _ in taken):
            labels.append((match.start(), match.end(), "final"))
    return labels


def find_mentions(text: str, date_spans: list[tuple[int, int]]) -> list[Mention]:
    """Work noun phrases with modifiers and numbering, minus references and non-work nouns."""
    candidates = [(m.start(), m.end(), m[0]) for m in WORK.finditer(text)]
    candidates += _final_labels(text, date_spans, candidates)
    mentions: list[Mention] = []
    covered = 0
    for start, end, noun in sorted(candidates):
        if start < covered:
            continue
        mention = _build_mention(text, start, end, noun, date_spans)
        if mention:
            mentions.append(mention)
            covered = mention.end
    return mentions


def _build_mention(text: str, start: int, end: int, noun: str, date_spans: list[tuple[int, int]]) -> Mention | None:
    lead_start, bad_lead = _modifier_start(text, start)
    if bad_lead or REFERENCE_BEFORE.search(text[max(0, lead_start - LOOKBACK) : lead_start]):
        return None
    exam_like = bool(STRONG.fullmatch(noun))
    tail = ""
    probe = end
    for _ in range(2):
        compound = COMPOUND_TAIL.match(text, probe)
        if not compound:
            break
        tail = (tail + " " + compound[0].strip()).strip()
        probe = compound.end()
    if EXCLUDED_TAIL.match(text, probe) or (not exam_like and EXCLUDED_TAIL_GENERIC.match(text, probe)):
        return None
    header = HEADER_PLURAL.match(text, probe)
    date_word = re.match(r"\s+date(?![A-Za-z])", text[probe:], re.IGNORECASE)
    if date_word:
        probe += date_word.end()

    def in_date(position: int) -> bool:
        return any(s <= position < e for s, e in date_spans)

    number = None
    found = NUMBER.match(text, probe)
    if found and not in_date(found.start("n")):
        number = found["n"]
        probe = found.end()
    elif header and exam_like and not any(s >= probe for s, _ in date_spans):
        return None  # a bare "Exam dates" heading; with dates after it ("Exam dates: Oct 14, Nov 18") it is a list
    elif not exam_like and NAMEABLE.search(noun):
        words: list[str] = []
        while len(words) < 2 and (name := NAME_WORD.match(text, probe)):
            word = name[1]
            if (
                word.lower() in NAME_STOP
                or WEEKDAY_PATTERN.fullmatch(word)
                or EXCLUDED_TAIL.match(" " + word)
                or EXCLUDED_TAIL_GENERIC.match(" " + word)
                or re.fullmatch(MONTH_NAMES, word, re.IGNORECASE)
                or in_date(name.start(1))
            ):
                break
            words.append(word)
            probe = name.end()
        number = " ".join(words) or None
    title = _title(text[lead_start:start], noun, number.lstrip("#") if number else None, tail)
    return Mention(
        lead_start,
        probe,
        title,
        "exam" if exam_like else "assignment",
        exam_like,
        is_anchored(text, lead_start, date_spans),
    )


def is_anchored(text: str, start: int, date_spans: list[tuple[int, int]]) -> bool:
    """Nothing but dates, weekdays, row numbers and labels stands before the noun phrase."""
    if start > ANCHOR_WINDOW:
        return False  # a long run of text before the phrase is never just labels; also keeps huge lines linear
    prefix = _mask(text[:start], date_spans)
    leftovers = re.sub(
        r"\b(?:due|by|on|at|deadline|(?:due\s+)?dates?|[A-Za-z])\b|" + WEEKDAY_PATTERN.pattern + r"|[\d\W_]+",
        " ",
        prefix,
        flags=re.IGNORECASE,
    )
    return not leftovers.strip()


# --- Dates and times -------------------------------------------------------------------


@dataclass
class Context:
    year: int | None
    term: str
    tz: tzinfo | None
    window: tuple[int, int] | None = None
    last_month: int | None = None
    skipped: int = 0
    #: Document-level reading of ambiguous slash dates ("md"/"dm") and the date that showed it.
    slash_order: str = ""
    slash_proof: str = ""

    def __post_init__(self) -> None:
        if self.year is not None:
            early_ok = bool(re.search(r"spring|winter|summer", self.term, re.IGNORECASE))
            self.window = (self.year - 1 if early_ok else self.year, self.year + 1)

    @property
    def fall(self) -> bool:
        return bool(re.search(r"fall|autumn", self.term, re.IGNORECASE))


@dataclass
class Picked:
    mention: DateMention | None
    reason: str = ""


def _list_dates(dates: list[DateMention]) -> str:
    return ", ".join(d.text for d in dates)


def pick_date(text: str, dates: list[DateMention]) -> Picked:
    """The one date a clause means, or why it cannot be decided."""
    if not dates:
        return Picked(None)
    for index, current in enumerate(dates):
        following = dates[index + 1] if index + 1 < len(dates) else None
        gap = text[current.end : following.start] if following else ""
        bare_day = RANGE_TO_DAY.match(text, current.end)
        if (following and RANGE_BETWEEN.fullmatch(gap)) or bare_day:
            end = following.end if following and RANGE_BETWEEN.fullmatch(gap) else bare_day.end() if bare_day else 0
            return Picked(None, f"Multiple dates or a date range; review manually: {text[current.start : end].strip()}")
    first = dates[0]
    if WEEK_OF.search(text[: first.start]):
        return Picked(None, f"Only a week is given ({first.text}); review manually")
    if len(dates) == 1:
        if OPENING_BEFORE_DATE.search(text[: first.start]) and not DUE_CUE.search(text):
            return Picked(None, f"Only an opening date is given ({first.text}); the due date is not stated")
        return Picked(first)
    if any(
        re.fullmatch(r"\s*(?:,|or|and|&|/|and/or|,\s*or|,\s*and)\s*", text[a.end : b.start], re.IGNORECASE)
        for a, b in zip(dates, dates[1:])
    ):
        return Picked(None, f"Multiple dates or a date range; review manually: {_list_dates(dates)}")
    attached = [d for d in dates if CUE_BEFORE_DATE.search(text[max(0, d.start - 30) : d.start])]
    if len(attached) == 1:
        return Picked(attached[0])
    return Picked(None, f"Multiple dates or a date range; review manually: {_list_dates(dates)}")


def propose_year(month: int, ctx: Context) -> tuple[int, str]:
    year = required(ctx.year, "course year")
    if ctx.fall and month <= 5:
        return year + 1, (
            f"Year {year + 1} proposed: a January-May date in a Fall term belongs to the next year; confirm it"
        )
    if ctx.last_month is not None and ctx.last_month >= 10 and month <= 3:
        return year + 1, f"Year {year + 1} proposed because the date follows an autumn date; confirm it"
    return year, f"Year {year} proposed from the selected course; confirm it"


@dataclass
class Resolved:
    day: str | None
    notes: list[str] = field(default_factory=list)
    inference: str = ""


def _infer_slash_order(text: str, ctx: Context, weekday: int | None) -> tuple[str | None, list[str], str]:
    """Read an ambiguous slash date in the document's own order. Returns day, notes and year provenance."""
    parts = slash_month_day(text, ctx.slash_order)
    if parts is None or ctx.year is None:
        return None, [], ""
    month, day, given = parts
    year, inference = (given, "") if given is not None else propose_year(month, ctx)
    written = f"{MONTHS[month - 1]} {day}" + (f", {year}" if given is not None else "")
    iso, note = parse_date(written, year, weekday, ctx.window)
    if iso is None:
        return None, [], ""
    label = "Month/day" if ctx.slash_order == "md" else "Day/month"
    notes = [f"{label} order inferred from {ctx.slash_proof}; confirm it"] + ([note] if note else [])
    return iso, notes, inference


def resolve_date(mention: DateMention, ctx: Context, hint: str | None = None, hint_text: str = "") -> Resolved:
    text = mention.text
    result = Resolved(None)
    explicit_year = bool(re.search(r"\d{4}|\d[/.-]\d{1,2}[/.-]\d", text))
    year = ctx.year
    options = date_options(text, year) if year is not None else []
    if year is not None and not explicit_year and len(options) == 1:
        year, result.inference = propose_year(options[0].month, ctx)
    elif year is not None and not explicit_year:
        result.inference = f"Year {year} proposed from the selected course; confirm it"
    day, note = parse_date(text, year, mention.weekday, ctx.window)
    if day is None and note == "Ambiguous month/day order" and hint in {d.isoformat() for d in options}:
        day, note = hint, f"Month/day order read from the date row above ({hint_text or hint}); confirm it"
    elif day is None and note == "Ambiguous month/day order" and ctx.slash_order:
        inferred_day, inferred_notes, inference = _infer_slash_order(text, ctx, mention.weekday)
        if inferred_day:
            day, note, result.inference = inferred_day, "; ".join(inferred_notes), inference
    if day is None:
        result.inference = ""
        result.notes.append(note)
        return result
    result.day = day
    if note:
        result.notes.append(note)
    if result.inference:
        result.notes.append(result.inference)
        if not explicit_year:
            ctx.last_month = int(day[5:7])
    return result


def _zone_info(token: str, offset: str | None) -> tzinfo | None:
    name = token.upper()
    if offset:
        sign = -1 if offset[0] == "-" else 1
        digits = offset[1:].replace(":", "")
        hours, minutes = (int(digits), 0) if len(digits) <= 2 else (int(digits[:-2]), int(digits[-2:]))
        return timezone(sign * timedelta(hours=hours, minutes=minutes))
    if name in ("UTC", "GMT", "Z"):
        return timezone.utc
    if name in FIXED_ZONES:
        return timezone(timedelta(hours=FIXED_ZONES[name]))
    try:
        return ZoneInfo(ZONES.get(name) or token)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return None


def apply_zone(
    day: str | None, start: str | None, end: str | None, token: str, offset: str | None, ctx: Context
) -> tuple[str | None, str | None, str]:
    """Convert a stated zone to the course zone, or say that it could not be."""
    label = (token + (offset or "")).strip()
    source = _zone_info(token, offset)
    if token in AMBIGUOUS_ZONES:
        return (
            start,
            end,
            (
                f"Time zone {label} is ambiguous ({AMBIGUOUS_ZONES[token]}); the time was kept as written "
                "and not converted; check it"
            ),
        )
    if start is None:
        return start, end, f"Time zone {label} was stated; check the time"
    if day is None or ctx.tz is None or source is None:
        return start, end, f"Time zone {label} was stated and not converted to the course zone; check the time"
    moved: list[str] = []
    for value in (start, end):
        if value is None:
            continue
        stamp = datetime.combine(date.fromisoformat(day), clock_time.fromisoformat(value), source).astimezone(ctx.tz)
        if stamp.date().isoformat() != day:
            return None, None, f"{value} {label} falls on another day in the course zone; enter the time yourself"
        moved.append(stamp.strftime("%H:%M"))
    new_start, new_end = moved[0], (moved[1] if len(moved) > 1 else None)
    if (new_start, new_end) == (start, end):
        return start, end, ""
    return new_start, new_end, f"Time converted from {start}{'-' + end if end else ''} {label} to the course time zone"


def _paren_is_clock_time(text: str, opener: int) -> bool:
    """The parenthesis opened at `opener` holds nothing but one clock time or range that states am/pm."""
    closer = text.find(")", opener)
    inside = text[opener + 1 : closer] if closer > opener else ""
    return bool(re.search(r"[ap]\.?m", inside, re.IGNORECASE)) and _is_timeish(inside)


def pick_time(
    text: str,
    spans: list[tuple[int, int]],
    dates: list[DateMention],
    anchor: DateMention | None,
    mention: Mention,
    notes: list[str],
) -> tuple[str | None, str | None, str | None, str | None]:
    """Choose the clock time nearest the date inside this clause. Returns start, end, zone, zone offset."""
    plain = re.sub(r"(?<=\d)T(?=\d{2}:\d{2})", " ", text)
    masked = _mask(plain, [(d.start, d.end) for d in dates] + [(mention.start, mention.end)])
    # The hours of an offset ("UTC+02:00") belong to the zone, not to a second clock time.
    found = find_times(_mask(masked, [m.span() for m in UTC_OFFSET.finditer(masked)]))
    if anchor is not None and anchor.time_year:
        digits = anchor.time_year
        found.append(
            TimeMention(anchor.end, anchor.end + len(digits) + 2, f"{digits[:2]}:{digits[2:]}", None, "", "", True)
        )
    centre = (anchor.start, anchor.end) if anchor else (mention.start, mention.end)
    usable: list[tuple[int, int, TimeMention]] = []
    for item in found:
        low = max(0, item.start_pos - 30)
        before = _mask(text[low : item.start_pos], [(mention.start - low, mention.end - low)])
        paren_open, paren_close = text.rfind("(", 0, item.start_pos), text.rfind(")", 0, item.start_pos)
        in_paren = paren_open > paren_close
        has_date = in_paren and any(paren_open < d.start < item.start_pos or d.start > item.start_pos for d in dates)
        only_time = in_paren and _paren_is_clock_time(text, paren_open)  # "Final Exam (3-5 pm)"
        due_time = bool(DUE_TIME_BEFORE.search(before))  # "...class) due by 11:59pm" is the deadline's time
        if (TIME_LABEL.search(before) and not due_time) or (
            in_paren and not item.cued and not has_date and not only_time
        ):
            notes.append(
                f"A time in the same line ({text[item.start_pos : item.end_pos].strip()}) was not used: "
                "it looks like a class, office-hour or side note"
            )
            continue
        distance = (
            max(0, item.start_pos - centre[1]) if item.start_pos >= centre[1] else max(0, centre[0] - item.end_pos)
        )
        usable.append((distance - (8 if item.cued else 0), 0 if item.start_pos >= centre[1] else 1, item))
    if not usable:
        return None, None, None, None
    usable.sort(key=lambda row: row[:2])
    chosen = usable[0][2]
    for _, _, other in usable[1:]:
        notes.append(
            f"Another time in the line ({text[other.start_pos : other.end_pos].strip()}) was not used; check the time"
        )
    if chosen.error:
        notes.append(chosen.error)
        return None, None, None, None
    if chosen.note:
        notes.append(chosen.note)
    token, offset = stated_zone(masked, chosen.end_pos)
    return chosen.start, chosen.end, token, offset


def stated_zone(text: str, position: int) -> tuple[str | None, str | None]:
    """The zone written right after a clock time ("PT", "UTC+02:00", "Z", an IANA name) as token and offset."""
    zone = ZONE.match(text, position)
    if not zone:
        return None, None
    if zone["i"]:
        return zone["i"], None  # an unknown region name still warns in apply_zone
    if zone["zulu"]:
        return "Z", None
    if zone["u"]:
        return zone["u"], zone["off"] or "+0"
    return zone["z"], None


def foreign_zone_note(text: str, position: int, tz: str | None, year: int) -> str:
    """A warning when a zone is written after the clock time ending at `position` and is not the course zone."""
    token, offset = stated_zone(text, position)
    if token is None:
        return ""
    label = (token + (offset or "")).strip()
    source = None if token in AMBIGUOUS_ZONES else _zone_info(token, offset)
    try:
        course = ZoneInfo(tz) if tz else None
    except (ZoneInfoNotFoundError, ValueError):
        course = None
    if source is not None and course is not None:
        probes = [datetime(year, month, 15, 12, tzinfo=source) for month in (1, 7)]
        if all(p.utcoffset() == p.astimezone(course).utcoffset() for p in probes):
            return ""  # the same clock as the course in winter and summer
    return f"Time zone {label} was stated for the class time and not converted; check the times"


# --- Clauses ---------------------------------------------------------------------------


@dataclass
class Draft:
    title: str
    kind: Kind
    day: str | None = None
    start: str | None = None
    end: str | None = None
    notes: list[str] = field(default_factory=list)
    inference: str = ""
    context: str = ""
    raw: str = ""
    stateful: bool = False
    line: int = 0
    last_cell: bool = False
    own_date: bool = False


@dataclass
class TableDate:
    day: str
    text: str
    line: int
    options: frozenset[str] = frozenset()
    notes: list[str] = field(default_factory=list)


def _has_signal(text: str, year: int | None) -> bool:
    return bool(find_dates(text, year) or DUE_CUE.search(text) or UNDATED.search(text))


def split_segments(
    text: str, mentions: list[Mention], dates: list[DateMention], year: int | None
) -> list[tuple[int, int, list[Mention]]]:
    """Cut a clause between two work phrases when the first already has its own date or cue."""
    spans = [(d.start, d.end) for d in dates]
    cuts: list[tuple[int, int]] = []  # (end of left segment, start of next segment)
    left_start = 0
    for index in range(1, len(mentions)):
        previous, current = mentions[index - 1], mentions[index]
        gap = text[previous.end : current.start]
        separators = [
            m
            for m in SEPARATOR.finditer(gap)
            if not any(s <= previous.end + m.start() < e or s < previous.end + m.end() <= e for s, e in spans)
        ]
        if separators:
            cut = (previous.end + separators[-1].start(), previous.end + separators[-1].end())
        elif any(previous.end <= s and e <= current.start for s, e in spans):
            cut = (current.start, current.start)
        else:
            continue
        if _has_signal(text[left_start : cut[0]], year):
            cuts.append(cut)
            left_start = cut[1]
    bounds = [0, *[v for cut in cuts for v in cut], len(text)]
    segments = []
    for index in range(0, len(bounds), 2):
        start, end = bounds[index], bounds[index + 1]
        inside = [m for m in mentions if start <= m.start and m.end <= end + 1]
        if inside:
            segments.append((start, end, inside))
    return segments


def choose_mentions(text: str, mentions: list[Mention], anchor: DateMention | None) -> list[Mention]:
    """Keep a whole list of nouns ("Homework, quizzes and exams") or the phrase nearest the date."""
    unique: dict[str, Mention] = {}
    for mention in mentions:
        unique.setdefault(mention.title.casefold(), mention)
    mentions = list(unique.values())
    groups: list[list[Mention]] = [[mentions[0]]] if mentions else []
    for previous, current in zip(mentions, mentions[1:]):
        if LIST_GAP.fullmatch(text[previous.end : current.start]):
            groups[-1].append(current)
        else:
            groups.append([current])
    if len(groups) <= 1 or anchor is None:
        return groups[0] if groups else []

    def score(group: list[Mention]) -> int:
        nearest = group[-1] if group[-1].end <= anchor.start else group[0]
        weak = 0 if any(m.strong or m.anchored for m in group) else 50  # a bare noun mid-sentence rarely is the item
        if nearest.end <= anchor.start:
            return anchor.start - nearest.end + weak
        return max(0, nearest.start - anchor.end) + 20 + weak

    return min(groups, key=score)


def _count_draft(text: str) -> Draft | None:
    if HW_COUNT.search(text) or HW_COUNT_FIRST.search(text):
        return Draft("Homework sets", "group", notes=[NEEDS_DATE], context=text, raw=text.casefold())
    nouns = [m[1].lower() for m in OTHER_COUNT.finditer(text)]
    if nouns:
        title = " and ".join(dict.fromkeys(nouns)).capitalize()
        return Draft(title, "group", notes=[NEEDS_DATE], context=text, raw=text.casefold())
    return None


def _split_parentheses(text: str, year: int | None) -> tuple[list[re.Match[str]], str]:
    """Parentheses that name their own work ("Project work day (HW 7 due)"), and the text without the rest.

    A parenthetical that only describes the work outside it ("Essay 2 (3rd essay for Fri Oct 16 class) due by
    11:59pm": a date, no due cue of its own, while the outside has a work noun and a cue) is not a second
    item; its work words are blanked so the outside keeps the date.
    """
    inner = [m for m in re.finditer(r"\(([^()]*)\)", text) if WORK.search(m[1])]
    outside = _mask(text, [(m.start(), m.end()) for m in inner])
    if not inner or not (WORK.search(outside) and DUE_CUE.search(outside)):
        return inner, text
    described = [m for m in inner if find_dates(m[1], year) and not DUE_CUE.search(m[1])]
    blanks = [(m.start(1) + w.start(), m.start(1) + w.end()) for m in described for w in WORK.finditer(m[1])]
    return [m for m in inner if m not in described], _mask(text, blanks)


def clause_drafts(text: str, ctx: Context, table: TableDate | None = None) -> list[Draft]:
    """Zero or more draft items for one clause of text."""
    if EXAMPLE.search(text) and WORK.search(text) and find_dates(text, ctx.year):
        ctx.skipped += 1  # illustration prose is no deadline, but the summary tells the user it was skipped
        return []
    if NEGATED.search(text) or EXAMPLE.search(text) or PRIOR.search(text):
        return []
    inner, text = _split_parentheses(text, ctx.year)
    if inner and WORK.search(_mask(text, [(m.start(), m.end()) for m in inner])):
        # "Project work day (HW 7 due)": the parenthetical names its own work.
        drafts = clause_drafts(_mask(text, [(m.start(), m.end()) for m in inner]), ctx, table)
        for match in inner:
            drafts.extend(clause_drafts(match[1], ctx, table))
        return drafts
    dates = find_dates(text, ctx.year)
    spans = [(d.start, d.end) for d in dates]
    if not dates and (counted := _count_draft(text)):
        return [counted]
    mentions = find_mentions(text, spans)
    if PRESENTATIONS_AND_REPORT.search(text) and (dates or DUE_CUE.search(text) or UNDATED.search(text)):
        both = [
            Mention(0, 0, "Project presentation", "assignment", False, True),
            Mention(0, 0, "Project final report", "assignment", False, True),
        ]
        return _segment_drafts(text, both, dates, ctx, table, 0, keep_all=True)
    drafts: list[Draft] = []
    segments = split_segments(text, mentions, dates, ctx.year) if len(mentions) > 1 else [(0, len(text), mentions)]
    for start, end, inside in segments:
        if inside:
            drafts.extend(
                _segment_drafts(
                    text[start:end],
                    inside,
                    [
                        replace(d, start=d.start - start, end=d.end - start)
                        for d in dates
                        if start <= d.start and d.end <= end
                    ],
                    ctx,
                    table,
                    start,
                )
            )
    if not drafts and dates and not WORK.search(text):
        drafts = _unrecognised_work_drafts(text, dates, ctx, table)
    return drafts


GENERIC_TITLE_WORDS = 6
LEADING_FILLER = re.compile(
    r"^(?:(?:the|a|an|your|our|all|any|each|every|please|note|that|and|also)\s+)+", re.IGNORECASE
)
TRAILING_FILLER = re.compile(
    r"(?:\s+(?:is|are|will\s+be|be|was|were|must\s+be|should\s+be|to\s+be|and|the|a|an))+$", re.IGNORECASE
)


def _unrecognised_title(text: str, cue: re.Match[str], dates: list[DateMention]) -> str:
    """The words in front of a due cue ("Chapter 3 summary due Sep 21"), or nothing when they are prose."""
    before = _mask(text[: cue.start()], [(d.start, d.end) for d in dates])
    pieces = [p for p in re.split(r"[:;|–—]|\s-\s", before) if p.strip()]
    words = re.sub(WEEKDAY_PATTERN, " ", pieces[-1] if pieces else "").split()
    title = TRAILING_FILLER.sub("", LEADING_FILLER.sub("", " ".join(words))).strip(" ,.-")
    if title.count("(") != title.count(")"):
        title = textclean.drop_unbalanced_brackets(title).strip(" ,.-")
    if not re.search(r"[A-Za-z0-9]{2}", title) or len(title.split()) > GENERIC_TITLE_WORDS:
        return ""
    if all(word.lower().strip("().,") in STOPWORDS | NAME_STOP for word in title.split()):
        return ""  # nothing but filler words ("class)", "the", "this")
    return _title_case(title)[:200]


def _unrecognised_work_drafts(
    text: str, dates: list[DateMention], ctx: Context, table: TableDate | None
) -> list[Draft]:
    """A due cue and a date with no recognised work word: propose it under the words in front of the cue.

    Never drop a stated deadline silently; the review warning says the title was not recognised as coursework.
    """
    cue = DUE_CUE.search(text)
    if not cue or not any(d.start >= cue.end() for d in dates):
        return []
    title = _unrecognised_title(text, cue, dates)
    if not title:
        return []
    found = [Mention(0, cue.start(), title, "assignment", False, True)]
    drafts = _segment_drafts(text, found, dates, ctx, table, 0, keep_all=True)
    for draft in drafts:
        draft.notes.append("The work type was not recognised; the title is the text before 'due'; check it")
    return drafts


def _segment_drafts(
    text: str,
    mentions: list[Mention],
    dates: list[DateMention],
    ctx: Context,
    table: TableDate | None,
    offset: int,
    keep_all: bool = False,
) -> list[Draft]:
    spans = [(d.start, d.end) for d in dates]
    if not keep_all:
        mentions = [
            replace(m, start=max(0, m.start - offset), end=max(0, m.end - offset)) if offset else m for m in mentions
        ]
        mentions = [replace(m, anchored=is_anchored(text, m.start, spans)) for m in mentions]
    picked = pick_date(text, dates)
    chosen = mentions if keep_all else choose_mentions(text, mentions, picked.mention or (dates[0] if dates else None))
    drafts = []
    for mention in chosen:
        draft = _draft_for(text, mention, dates, picked, ctx, table)
        if draft:
            drafts.append(draft)
    return drafts


def offset_from_anchor(text: str, anchor: DateMention, day: str) -> tuple[str, str] | None:
    """The date "one week after Oct 5" means (and the note saying so), or None when no offset precedes the date."""
    found = OFFSET_BEFORE_DATE.search(text[: anchor.start])
    if not found:
        return None
    word = found["n"].lower()
    count = int(word) if word.isdigit() else NUMBER_WORDS.get(word, 1)
    days = count * (7 if found["unit"].lower() == "week" else 1)
    if found["way"].lower().startswith(("before", "prior")):
        days = -days
    try:
        moved = date.fromisoformat(day) + timedelta(days=days)
    except (OverflowError, ValueError):
        return None
    phrase = " ".join(text[found.start() : anchor.end].split())
    return moved.isoformat(), f"Computed from '{phrase}' ({moved:%b} {moved.day}, {moved.year}); confirm it"


def _eligible(text: str, mention: Mention, dates: list[DateMention], table: TableDate | None) -> bool:
    """Whether a work phrase becomes a proposal: it needs a date or a pending cue, and a strong reason to be one."""
    after = text[mention.end :]
    cue = DUE_CUE.search(after) or DUE_CUE.search(text[: mention.start])
    if dates:
        return mention.strong or mention.anchored or bool(cue)
    pending_cue = UNDATED.search(after) or RELATIVE.search(after) or DUE_CUE.search(after)
    eligible = bool(pending_cue) and (mention.strong or mention.anchored or bool(DUE_CUE.search(after[:120])))
    return eligible or bool(table and (mention.strong or mention.anchored))


def _draft_for(
    text: str, mention: Mention, dates: list[DateMention], picked: Picked, ctx: Context, table: TableDate | None
) -> Draft | None:
    if re.search(r"\b(?:office|student|TA)\s+hours?\b", text[: mention.start], re.IGNORECASE):
        return None
    if not _eligible(text, mention, dates, table):
        if dates:
            ctx.skipped += 1
        return None
    draft = Draft(mention.title, mention.kind, context=text.strip()[:400], raw=text.casefold())
    anchor = picked.mention
    if dates:
        draft.own_date = True
        if anchor is None:
            draft.notes.append(picked.reason)
        else:
            resolved = resolve_date(anchor, ctx, table.day if table else None, table.text if table else "")
            draft.day, draft.inference = resolved.day, resolved.inference
            draft.notes.extend(resolved.notes)
            if resolved.day and (moved := offset_from_anchor(text, anchor, resolved.day)):
                draft.day = moved[0]
                draft.notes.append(moved[1])
    elif table:
        draft.day, draft.inference = table.day, f"Date taken from the date row above ({table.text}); confirm it"
        draft.notes.append(draft.inference)
        draft.context = f"{table.text} | {draft.context}"
    else:
        draft.notes.append(NEEDS_DATE)
        draft.stateful = not UNDATED.search(text) and mention.anchored
    notes: list[str] = []
    draft.start, draft.end, token, offset = pick_time(text, [], dates, anchor, mention, notes)
    draft.notes.extend(notes)
    if token:
        draft.start, draft.end, note = apply_zone(draft.day, draft.start, draft.end, token, offset, ctx)
        if note:
            draft.notes.append(note)
    if TENTATIVE.search(text) or (draft.day and TO_CONFIRM.search(text)):
        draft.notes.append("Tentative, optional, extra-credit or make-up work; confirm it is a real deadline")
    draft.notes = list(dict.fromkeys(note for note in draft.notes if note))
    return draft


# --- Lines and pages -------------------------------------------------------------------


def split_clauses(cell: str) -> list[str]:
    clauses: list[str] = []
    for sentence in textclean.split_sentences(cell):
        for part in re.split(r"\s*;\s*", sentence):
            if clauses and re.match(r"(?:due|deadline|closes?|by)\b", part, re.IGNORECASE) and not WORK.search(part):
                clauses[-1] += "; " + part
            elif part.strip():
                clauses.append(part.strip())
    return clauses


def _is_dateish(cell: str, year: int | None) -> bool:
    """One date, optionally with one clock time or range ("Oct 8, 6:30 PM"), and nothing else."""
    dates = find_dates(cell, year)
    if len(dates) != 1 or WORK.search(cell):
        return False
    rest = _mask(cell, [(d.start, d.end) for d in dates])
    found = find_times(rest)
    if len(found) > 1:
        return False
    rest = _mask(rest, [(t.start_pos, t.end_pos) for t in found])
    rest = re.sub(WEEKDAY_PATTERN.pattern + r"|\b(?:due|by|at|on)\b|[\W_]+", " ", rest, flags=re.IGNORECASE)
    return not rest.strip()


def _is_timeish(cell: str) -> bool:
    found = find_times(cell)
    if len(found) != 1:
        return False
    rest = cell[: found[0].start_pos] + " " + cell[found[0].end_pos :]
    return not re.sub(r"\b(?:due|by|at|from|am|pm)\b|[\W_]+", " ", rest, flags=re.IGNORECASE).strip()


def _neighbour(cells: list[str], index: int, step: int) -> str | None:
    """The adjacent table cell, looking past bare row numbers and weekday names."""
    i = index + step
    while 0 <= i < len(cells) and (
        re.fullmatch(r"\d{1,3}\.?", cells[i].strip()) or WEEKDAY_PATTERN.fullmatch(cells[i].strip())
    ):
        i += step
    return cells[i] if 0 <= i < len(cells) else None


@dataclass(frozen=True)
class RowShape:
    """Which cells of a table row hold only a date (with an optional time) and which name work."""

    dated: tuple[int, ...]
    works: frozenset[int]

    @classmethod
    def of(cls, cells: list[str], year: int | None) -> "RowShape":
        dated = tuple(i for i, c in enumerate(cells) if _is_dateish(c, year))
        works = frozenset(i for i, c in enumerate(cells) if WORK.search(c) and not find_dates(c, year))
        return cls(dated, works)


def _paired_date(cells: list[str], index: int, shape: RowShape) -> str | None:
    """In a row of several date/work pairs, the nearest date cell on this work cell's own side.

    Date-first rows ("Sep 15 | HW 1 due | Sep 22 | HW 2 due") take the date before the work cell;
    work-first rows ("HW 1 due | Sep 15 | HW 2 due | Sep 22") the date after it. None when the row is not
    such a repeated layout or another work cell sits between the two.
    """
    if len(shape.dated) < 2 or len(shape.works) < 2 or index not in shape.works:
        return None
    step = -1 if shape.dated[0] < min(shape.works) else 1
    nearest = [i for i in shape.dated if (i - index) * step > 0]
    if not nearest:
        return None
    pick = max(nearest) if step < 0 else min(nearest)
    between = range(min(pick, index) + 1, max(pick, index))
    return None if any(i in shape.works for i in between) else cells[pick]


def _row_text(cells: list[str], index: int, ctx: Context, shape: RowShape) -> str:
    """A work cell with the date and time cells of its row: the neighbours, else the row's only date cell.

    A Topic (or Reading) column between the date and the work cell does not hide the date.
    """
    cell = cells[index]
    side = [c for c in (_neighbour(cells, index, -1), _neighbour(cells, index, 1)) if c]
    if (paired := _paired_date(cells, index, shape)) is not None:
        return " ".join([cell, paired, *[c for c in side if _is_timeish(c)]])
    row_dates = [cells[i] for i in shape.dated if i != index]
    date_cells = [c for c in side if _is_dateish(c, ctx.year)] if len(row_dates) <= 1 else row_dates
    if not date_cells:
        date_cells = row_dates
    if len(date_cells) > 1:
        # Several dates in one row cannot be told apart here; keep them so the item says so.
        return " ".join([cell, *date_cells])
    return " ".join([cell, *date_cells, *[c for c in side if _is_timeish(c)]])


def line_drafts(line: str, ctx: Context, table: TableDate | None) -> list[Draft]:
    """Drafts for one logical line; adjacent date/time cells of a table row join their work cell."""
    cells = line.split(" | ")
    drafts: list[Draft] = []
    shape = RowShape.of(cells, ctx.year) if len(cells) > 1 else RowShape((), frozenset())
    for index, cell in enumerate(cells):
        text = cell
        if index in shape.works:
            text = _row_text(cells, index, ctx, shape)
        for clause in split_clauses(text):
            for draft in clause_drafts(clause, ctx, table):
                draft.last_cell = index == len(cells) - 1
                if len(cells) > 1:
                    draft.context = " | ".join(cells)[:400] if text != cell else draft.context
                drafts.append(draft)
    if len(cells) > 1 and not find_dates(line, ctx.year) and (counted := _count_draft(" ".join(cells))):
        # "30% | Homeworks | 3 sets of ..." names a count across table columns.
        if not any(d.kind == "group" and d.title == counted.title for d in drafts):
            counted.context = " ".join(cells)[:400]
            drafts.append(counted)
    return drafts


def _wrapped_title_end(previous: str, line: str, year: int | None) -> bool:
    """A short tail that finishes a title, then the due cue and any date: the line wraps a long work title.

    The line must have no work noun of its own, the cue within six words, no date in front of the cue (a
    date row that merely follows a title line is a different row), and the line above must look like a
    title (three words or more), so a bare heading is not glued to an unrelated "X due ...".
    """
    cue = DUE_CUE.search(line)
    if not cue or WORK.search(line) or len(previous.split()) < 3:
        return False
    return len(line[: cue.start()].split()) <= 6 and not any(d.start < cue.start() for d in find_dates(line, year))


def _closes_parenthesis(previous: str, line: str) -> bool:
    """The line above leaves a parenthesis open and this line closes it ("Essay 2 (3rd essay for" / "Fri Oct 16 class)")."""
    return previous.count("(") > previous.count(")") and line.count(")") > line.count("(")


def _continues(previous: str, line: str, year: int | None) -> bool:
    """A wrapped line belongs to the previous one (task name, then 'due ...' or the date)."""
    if "|" in previous or "|" in line:
        return False
    previous_work = bool(WORK.search(previous))
    if re.search(r"[.!?;]$", previous):
        # "Essay 1: Blue Book (9/10)." then "due by 1:45pm": a due-time line still belongs to the title above.
        return previous_work and not DUE_CUE.search(previous) and bool(DUE_TIME_LINE.match(line))
    line_dates = find_dates(line, year)
    previous_dates = find_dates(previous, year)
    if previous_work and not previous_dates:
        if line[:1].islower():
            return True  # "Assignment Alpha: write a long" / "reflection on the reading, due Nov 19"
        if DANGLING.search(previous) and line_dates and line_dates[0].start == 0:
            return True  # "Assignment Alpha is due" / "November 19, 2026 at 17:00."
    if WORK.search(line) and line_dates:
        return False
    if (
        previous_work
        and not previous_dates
        and (_wrapped_title_end(previous, line, year) or _closes_parenthesis(previous, line))
    ):
        return True  # "Programming Assignment 3: Binary" / "Search Trees due September 10"
    if re.match(r"[a-z]|(?:due|deadline|by|at)\b", line, re.IGNORECASE) and (
        line[0].islower() or re.match(r"(?:due|deadline|by|at)\b", line, re.IGNORECASE)
    ):
        return True
    if previous_work and not previous_dates and _is_dateish(line, year) and not DUE_CUE.search(previous):
        return True
    time_start = re.match(r"\d{1,2}(?::\d{2})?\s*(?:[ap]\.?m|[-–—])", line, re.IGNORECASE)
    return bool(previous_work and previous_dates and time_start and not find_times(previous))


def merge_continuations(lines: list[str], year: int | None) -> list[str]:
    merged: list[str] = []
    for line in lines:
        if merged and "|" in merged[-1] and "|" in line and not WORK.search(line):
            # A table cell that wraps: the date lands in the same column of the next line.
            before, last = merged[-1].rsplit(" | ", 1)
            cell = line.rsplit(" | ", 1)[1]
            if (
                WORK.search(last)
                and not find_dates(last, year)
                and not DANGLING.search(last)
                and _is_dateish(cell, year)
            ):
                merged[-1] = f"{before} | {last} {cell}"
        if merged and _continues(merged[-1], line, year):
            merged[-1] += " " + line
        else:
            merged.append(line)
    return merged


def date_only(line: str, ctx: Context) -> tuple[DateMention, bool] | None:
    """A line that is only a date (a Canvas-style date cell); True when it also carries a time."""
    flat = line.replace(" | ", "  ")
    dates = find_dates(flat, ctx.year)
    if len(dates) != 1 or WORK.search(flat):
        return None
    rest = re.sub(WEEKDAY_PATTERN.pattern, " ", _mask(flat, [(dates[0].start, dates[0].end)]), flags=re.IGNORECASE)
    found = find_times(rest)
    rest = _mask(rest, [(t.start_pos, t.end_pos) for t in found])
    if re.sub(r"\b(?:due|by|at|on)\b|[\W_]+", " ", rest, flags=re.IGNORECASE).strip():
        return None
    return dates[0], bool(found)


def _adopt_neighbour_date(
    drafts: list[Draft],
    row: TableDate,
    complete: TableDate | None,
    number: int,
    line: str,
    mention: DateMention,
    has_time: bool,
) -> None:
    """Give the date-less drafts of the line above the date in this date-only row (or flag the ambiguity)."""
    for draft in drafts:
        if complete and number - complete.line <= 4 and not has_time:
            draft.notes.append(f"The date could be {complete.text} (row above) or {row.text} (row below); choose one")
            continue
        draft.day, draft.stateful = row.day, False
        draft.inference = f"Date taken from the neighbouring date row ({row.text}); confirm it"
        draft.notes = [n for n in draft.notes if n != NEEDS_DATE] + [draft.inference]
        draft.context = f"{draft.context} | {row.text}"
        if has_time:
            start, end, _ = times(line.replace(" | ", " ").replace(mention.text, " "))
            draft.start = draft.start or start
            draft.end = draft.end if draft.start != start else draft.end or end


def _adopt_wrapped_date(previous: list[Draft], line: str, ctx: Context) -> None:
    """A wrapped table cell: the date arrives in the last column of the next line."""
    cells = line.split(" | ")
    if not _is_dateish(cells[-1], ctx.year):
        return
    waiting = [d for d in previous if d.day is None and d.last_cell and d.stateful]
    if not waiting:
        return
    resolved = resolve_date(find_dates(cells[-1], ctx.year)[0], ctx)
    for draft in waiting:
        if resolved.day:
            draft.day, draft.stateful = resolved.day, False
            draft.notes = [n for n in draft.notes if n != NEEDS_DATE] + resolved.notes
            draft.inference = resolved.inference
            draft.context = f"{draft.context} | {line}"[:400]


def scan_page(lines: list[str], ctx: Context) -> list[Draft]:
    drafts: list[Draft] = []
    forward: TableDate | None = None
    complete: TableDate | None = None
    previous_line_drafts: list[Draft] = []
    lines = merge_continuations(lines, ctx.year)
    for number, line in enumerate(lines):
        only = date_only(line, ctx)
        if only:
            mention, has_time = only
            resolved = resolve_date(mention, ctx)
            if resolved.day is None:
                forward = complete = None
                continue
            row = TableDate(resolved.day, line.replace(" | ", " ").strip(" .,;:"), number, notes=resolved.notes)
            adjacent = [d for d in previous_line_drafts if d.day is None and d.stateful]
            _adopt_neighbour_date(adjacent, row, complete, number, line, mention, has_time)
            forward, complete = (None, row) if has_time else (row, complete)
            previous_line_drafts = []
            continue
        here = line_drafts(line, ctx, forward if forward and forward.line == number - 1 else None)
        if previous_line_drafts and "|" in line and number:
            _adopt_wrapped_date(previous_line_drafts, line, ctx)
        for draft in here:
            draft.line = number
        drafts.extend(here)
        previous_line_drafts = here
        forward = None
    return drafts


def detect_term(pages: list[Page], year: int | None) -> str:
    """A 'Fall 2026' style heading is the only term evidence used when the course has none."""
    if year is None:
        return ""
    for page in pages[:3]:
        match = re.search(rf"\b(Fall|Autumn)\b[\s,]*(?:semester|term)?[\s,]*{year}\b", page.text, re.IGNORECASE)
        if match:
            return "Fall"
    return ""


def looks_like_website_capture(pages: list[Page]) -> bool:
    for page in pages:
        text = textclean.normalize(page.text)
        if SNAPSHOT_HINTS.search(text) or URL_FOOTER.search(text):
            return True
        if any(textclean.STAMP.match(line) or textclean.PRINTED.match(line) for line in text.splitlines()):
            return True
    return False


def detect_slash_order(pages: list[Page]) -> tuple[str, str]:
    """The month/day order the whole document uses, from slash dates that can only be read one way.

    Returns ("md" or "dm", "9/25 on page 2"); ("", "") when the document shows no evidence or both orders.
    """
    proofs: dict[str, str] = {}
    for number, page in enumerate(pages, 1):
        uncertain = [" ".join(box.split()) for box in page.uncertain]
        for mention in find_dates(page.text):
            order = slash_reading(mention.text)
            if order and not any(mention.text in box for box in uncertain):
                proofs.setdefault(order, f"{mention.text} on page {number}")
    if len(proofs) != 1:
        return "", ""
    order, proof = next(iter(proofs.items()))
    return order, proof


def _zone(tz: str | None) -> ZoneInfo | None:
    if not tz:
        return None
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def _fold_same_day(
    items: list[WorkItem],
    seen: dict[tuple[str, str | None, str | None, str | None, str, str], int],
    key: tuple[str, str | None, str | None, str | None, str, str],
    draft: Draft,
    evidence: Evidence,
    notes: list[str],
) -> bool:
    """Merge a mention with a time and a mention of the same work and day without one into the timed proposal.

    A timed and an all-day mention are one exam, not two; two different times stay separate for review.
    """
    for index, item in enumerate(items):
        if item.day != draft.day or item.title.casefold() != draft.title.casefold():
            continue
        if (item.start is None) == (draft.start is None):
            continue
        merged = replace(
            item,
            evidence=tuple(dict.fromkeys((*item.evidence, evidence))),
            warnings=tuple(dict.fromkeys((*item.warnings, *notes))),
        )
        if item.start is None:
            merged = replace(merged, start=draft.start, end=draft.end, all_day=False)
        items[index] = merged
        seen[key] = index
        return True
    return False


def _add_draft(
    items: list[WorkItem],
    seen: dict[tuple[str, str | None, str | None, str | None, str, str], int],
    draft: Draft,
    page: Page,
    page_number: int,
    course_id: str,
    source_id: str,
) -> None:
    """Turn one scanned draft into a proposal, folding it into an equivalent one already found."""
    notes = list(dict.fromkeys(draft.notes))
    if (
        draft.day
        and page.ocr
        and any(
            re.search(r"\d", box) and " ".join(box.split()).casefold() in " ".join(draft.context.split()).casefold()
            for box in page.uncertain
        )
    ):
        # A date read from a low-confidence OCR box is never auto-resolved.
        draft.day = None
        notes.append("Low-confidence OCR text near this date; confirm it against the source")
    uncertainty = "; ".join(notes)
    if page.ocr:
        notes.append("Check OCR text against the source")
    # Equivalent dates and OCR routes identify the same proposal;
    # unresolved or conflicting dates/times still need separate review.
    key = (
        draft.title.casefold(),
        draft.day,
        draft.start,
        draft.end,
        "" if draft.day else draft.raw,
        "" if draft.day else uncertainty,
    )
    evidence = Evidence(source_id, page_number, " ".join(draft.context.split())[:1200], page.ocr, draft.inference)
    if key in seen:
        previous = items[seen[key]]
        items[seen[key]] = replace(
            previous,
            evidence=tuple(dict.fromkeys((*previous.evidence, evidence))),
            warnings=tuple(dict.fromkeys((*previous.warnings, *notes))),
        )
        return
    if draft.day and _fold_same_day(items, seen, key, draft, evidence, notes):
        return
    seen[key] = len(items)
    items.append(
        WorkItem(
            new_id(),
            course_id,
            draft.title,
            draft.kind,
            draft.day,
            draft.start,
            draft.end,
            all_day=draft.start is None,
            date_status="needs_review" if draft.day else "needs_date",
            evidence=(evidence,),
            warnings=tuple(notes),
        )
    )


def extract(
    pages: list[Page], course_id: str, source_id: str, year: int | None, term: str = "", tz: str | None = None
) -> Extraction:
    if year is not None and not 1 <= year <= 9998:
        raise ValueError("Course year must be between 1 and 9998")
    if not pages or not any(page.text.strip() for page in pages):
        raise ValueError("No readable text was found; try another file or add work manually")
    ctx = Context(year, term or detect_term(pages, year), _zone(tz))
    ctx.slash_order, ctx.slash_proof = detect_slash_order(pages)
    warnings: list[str] = []
    if looks_like_website_capture(pages):
        warnings.append(
            "Snapshot only: linked pages and later announcements are not included. "
            "Import them separately or add work manually."
        )
    items: list[WorkItem] = []
    seen: dict[tuple[str, str | None, str | None, str | None, str, str], int] = {}
    for page_number, page in enumerate(pages, 1):
        for draft in scan_page(textclean.clean_lines(page.text), ctx):
            _add_draft(items, seen, draft, page, page_number, course_id, source_id)
    if not any(item.day for item in items):
        warnings.append(
            "No exact dated deadlines found. Review Needs dates, add manually, paste an update, or import later."
        )
    if ctx.skipped:
        warnings.append(
            f"{ctx.skipped} line(s) with a date and a possible work word were skipped because they did not "
            "look like deadlines; check the source if something is missing."
        )
    return Extraction(tuple(items), tuple(warnings))
