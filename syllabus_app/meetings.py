"""Conservative class schedule proposals and bounded, side-effect-free expansion."""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
import re

from syllabus_app import textclean
from syllabus_app.dates import DATE_PATTERN, MONTH_NAMES, parse_date
from syllabus_app.domain import (
    MAX_SEMESTER_DAYS,
    Course,
    DatedSession,
    Evidence,
    MeetingPattern,
    MeetingProposal,
    Page,
    WorkItem,
    confirm,
    new_id,
)
from syllabus_app.extraction import Context, foreign_zone_note, times
from syllabus_app.meeting_patterns import (
    DAY_NAMES,
    OFFICE,
    TIME_RANGE,
    TIME_SINGLE,
    TRAILING_KIND,
    WORD_DAYS,
    DAY_LIST,
    Slot,
    parse_weekdays,
    slots_in,
    split_by_kind,
    split_lead,
)

__all__ = ["DAY_NAMES", "parse_weekdays", "extract_meetings", "expand_meetings"]

HEADING = re.compile(
    r"^\s*(?:\d{1,2}[.)]\s*)?(?P<head>(?:[A-Za-z][^:;|]*?\b)?(?:schedule|calendar|outline|timeline)\b[^:;|]*?)\s*:?\s*(?P<rest>.*)$",
    re.I,
)
NOT_CLASS_HEADING = re.compile(
    r"office|exam|final|test|academic|registrar|holiday|grading|due date|deadline|important|add/drop|withdraw", re.I
)
HEADER_ROW = re.compile(r"\b(?:date|day)\b.*\b(?:topic|topics|lecture|subject|title|content|description)\b", re.I)
STOP = re.compile(
    r"^(?:instructor|professor|teaching assistant|contact|email|grading|assignments?|exams?|textbooks?|references|policies"
    r"|prerequisites|course description|learning outcomes)\b",
    re.I,
)
NOISE = re.compile(r"https?://|^www\.", re.I)
CANCEL = re.compile(
    r"\b(?:no (?:class|classes|lecture|meeting|school)|class(?:es)? (?:is |are )?(?:cancel[el]*ed|does not meet|will not meet)"
    r"|cancel[el]*ed|holiday|recess|closed|closure|instructor ill|reading (?:day|period)"
    r"|(?:spring|winter|fall|autumn|thanksgiving|mid-?term) break|labor day|thanksgiving|martin luther king|\bmlk\b"
    r"|presidents'? day|memorial day|juneteenth|independence day|veterans'? day|columbus day|indigenous peoples)\b",
    re.I,
)
EXAM = re.compile(r"\b(?:midterm|final exam|exam|test)\b", re.I)
NOT_EXAM = re.compile(
    r"(?:review|prep(?:aration)?|study|practice|preparing|before|after)\s+(?:for\s+|of\s+)?(?:the\s+|your\s+)?(?:\w+\s+){0,2}$",
    re.I,
)
NOT_EXAM_AFTER = re.compile(
    r"^\s*(?:#?\d+\s*)?(?:review|prep|session|help|study|practice|discussion|solutions?|recap|overview)", re.I
)
DEADLINE = re.compile(r"\b(?:due|deadline|submit|hand[- ]?in|turn in)\b", re.I)
WORK_NOUN = (
    r"(?:homework|hw|assignment|problem sets?|pset|papers?|essay|report|project|quiz|lab|reading|response|"
    r"proposal|draft|worksheet|presentation|exam|midterm|final)\w*"
)
DUE_CLAUSE = re.compile(
    rf"(?:{WORK_NOUN}\s*#?\d*[a-z]?\s*(?:[:,-]\s*)?)?(?:(?:is|are)\s+)?(?:due|deadline|submit(?:ted)?|hand[- ]?in|turn in)\b[^;]*",
    re.I,
)
DUE_PAREN = re.compile(
    rf"(?:[;,]\s*)?(?:{WORK_NOUN}\s*#?\d*[a-z]?\s*)?[(\[][^)\]]*\b(?:due|deadline|submit)\b[^)\]]*[)\]]", re.I
)
ALTERNATING = re.compile(r"\bevery other\b|\balternat\w*|\bbi-?weekly\b|\b(?:odd|even) weeks\b", re.I)
CLOCK = re.compile(
    r"\s*\b\d{1,2}:\d{2}\s*(?:[ap]\.?m\.?)?(?:\s*(?:[-–—]|to)\s*\d{1,2}:\d{2}\s*(?:[ap]\.?m\.?)?)?", re.I
)
PREFIX = re.compile(
    rf"^\s*(?:(?P<weekof>(?:week|wk)\.?\s+of)|(?:(?:week|wk|w|lecture|lec|session|class|day|meeting|unit|module)\.?\s*)?#?\s*\d{{1,3}}[a-z]?[.):]?)?"
    rf"\s*[|:,\-–—]?\s*(?:(?P<dow>(?i:{WORD_DAYS}))[,.]?\s*)?[|:,\-–—]?\s*",
    re.I,
)
DOW_AFTER = re.compile(rf"^\s*[(\[]?(?P<dow>(?i:{WORD_DAYS}))[)\]]?[,.]?(?=\s|$|[|:\-–—])")
DATE_LIST_NEXT = re.compile(r"\s*(?:,|&|\band\b|/)\s*")
RANGE_AFTER = re.compile(
    rf"^\s*(?:-|–|—|\bto\b|\bthrough\b|\bthru\b)\s*(?:\d{{1,2}}(?!\d|:\d|\s*[ap]\.?m\b|\s*/)|(?:{MONTH_NAMES})\b|\d{{4}}-\d)",
    re.I,
)
SLASH = re.compile(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?")
EXPLICIT_YEAR = re.compile(r"\d{4}|\d[/.-]\d{1,2}[/.-]\d")
NO_CLASS_LIST = re.compile(
    r"^\s*(?:no\s+(?:class(?:es)?|lectures?|school)|(?:university\s+|school\s+)?holidays?|"
    r"class(?:es)?\s+(?:is\s+|are\s+)?cancel+ed|(?:fall|spring|winter|thanksgiving)\s+break|reading\s+days?)"
    r"\s*(?:\([^)]*\))?\s*[:\u2013\u2014-]\s*(?P<dates>.+)$",
    re.I,
)
CELLS = re.compile(r"\s{2,}|\s*\|\s*")
DAY_INDEX = {name[:3].lower(): i for i, name in enumerate(DAY_NAMES)}


@dataclass
class Row:
    """One dated schedule row as read, before its dates are resolved."""

    page: int
    ocr: bool
    line: str
    raw_dates: list[str]
    unresolved: str = ""
    weekday: int | None = None
    topic: str = ""
    topic_col: int | None = None
    notes_col: int | None = None
    notes: list[str] = field(default_factory=list)
    cancel: bool = False
    uncertain: bool = False
    boxes: tuple[str, ...] = ()  # low-confidence OCR boxes of the page the row came from
    block: int = 0
    rest: str = ""


class Scanner:
    """Single pass over the pages; dated rows are resolved after the whole schedule block is known."""

    def __init__(
        self, pages: list[Page], course_id: str, source_id: str, year: int, tz: str | None = None, term: str = ""
    ) -> None:
        self.pages, self.course_id, self.source_id, self.year = pages, course_id, source_id, year
        self.tz = tz
        self.years = Context(year, term, None)  # the year rule shared with deadlines (January in a Fall term)
        self.rolled = False
        self.shifted: list[str] = []
        self.closed: list[Row] = []
        self.patterns: list[MeetingPattern] = []
        self.rows: list[Row] = []
        self.warnings: list[str] = []
        self.area = ""
        self.ctx = ""  # "office" while inside an office-hours block
        self.block = 0
        self.gap = False
        self.cancel_next = False
        self.row: Row | None = None
        self.columns: tuple[int, int] | None = None
        self.loose: list[Row] = []
        self.last_heading = ""
        self.page_number = 0
        self.page = Page("")
        self.label = "Class"
        self.block_lines: list[str] = []
        self.block_open = False
        self.after_complete = False
        self.pending_text = ""
        self.pending_label, self.pending_context = "Class", ""

    # ---- driving the scan -------------------------------------------------------------------------
    def run(self) -> MeetingProposal | None:
        for number, page in enumerate(self.pages, 1):
            self.page_number, self.page = number, page
            self.row = None
            for raw in textclean.normalize(page.text).expandtabs(4).splitlines():
                if not raw.strip():
                    self.gap = True
                    self.after_complete = False
                    continue
                self.feed(raw.rstrip())
            self.flush_pending("page end")
        return self.finish()

    def feed(self, raw: str) -> None:
        indent = len(raw) - len(raw.lstrip())
        body = raw.strip()
        if self.is_row_candidate(body):
            parts = [(body, indent)]
        else:
            parts = [
                (part, indent)
                for part in re.split(
                    r";|(?i:(?=\b(?:office hours|student hours|TA hours|class times|lecture times)\b)|(?=\b(?:Lectures?|Class meetings)\s*:))",
                    body,
                )
            ]
        for part, column in parts:
            text = " ".join(part.split()).strip(" |")
            if not text or NOISE.search(text) or textclean.is_print_metadata(text):
                continue
            self.line(part.strip(), text, column)
            self.gap = False

    def is_row_candidate(self, body: str) -> bool:
        return locate(body) is not None

    def line(self, original: str, text: str, indent: int) -> None:
        if OFFICE.search(text) or re.fullmatch(r"(?:Office|Student|TA)\s*:?", text, re.I):
            self.ctx = "office"
            self.drop_pending()
            self.area = "" if self.area != "schedule" else self.area
            self.row = None
            return
        if self.heading(text, indent):
            return
        if STOP.search(text):
            self.flush_pending("section")
            self.ctx, self.area, self.row = "", "", None
            self.loose = []
            return
        if self.no_class_list(text):
            return
        if self.dated_row(original, text, indent):
            return
        if self.weekly(text):
            return
        self.other_line(original, text, indent)

    def no_class_list(self, text: str) -> bool:
        """ "No class: Sep 8, Oct 13" or "Holidays: ..." names days the class does not meet."""
        found = NO_CLASS_LIST.match(text)
        if not found or self.ctx == "office":
            return False
        dates = [m[0] for m in DATE_PATTERN.finditer(found["dates"])]
        if not dates:
            return False
        row = Row(self.page_number, self.page.ocr, text[:200], dates, block=self.block)
        row.uncertain = any(any(d in box for box in self.page.uncertain) for d in dates)
        row.boxes = self.page.uncertain if self.page.ocr else ()
        if RANGE_AFTER.search(found["dates"]):
            row.unresolved = "Date ranges cannot be reduced to class days; list each day"
        self.closed.append(row)
        return True

    # ---- headings --------------------------------------------------------------------------------------
    def heading(self, text: str, indent: int) -> bool:
        header = HEADER_ROW.search(text) and not DATE_PATTERN.search(text) and len(text.split()) <= 8
        match = HEADING.match(text) if not header else None
        if match:
            head = re.sub(r"\([^)]*\)\s*$", "", match["head"]).strip()
            if len(head.split()) > 9 or NOT_CLASS_HEADING.search(head) or DATE_PATTERN.search(head):
                match = None
            elif self.ctx == "office" and not re.match(r"(?:class|course|lecture)\s+schedule\b", head, re.I):
                match = None
            elif locate(text):
                match = None
        if not header and not match:
            return False
        if header and self.ctx == "office":
            return False
        self.flush_pending("heading")
        self.ctx = ""
        self.start_area()
        if header:
            self.columns = header_columns(text, indent)
            return True
        rest = match["rest"].strip() if match else ""
        if rest:
            self.feed_inline(rest)
        return True

    def feed_inline(self, rest: str) -> None:
        if slots_in(rest)[0] and not self.is_row_candidate(rest):
            self.weekly_slots(rest, "Class", rest)
        else:
            self.feed(rest)

    def start_area(self) -> None:
        if self.area != "schedule":
            self.block += 1
            self.columns = None
        self.area = "schedule"
        self.row = None
        self.loose = []

    # ---- dated rows --------------------------------------------------------------------------------------
    def dated_row(self, original: str, text: str, indent: int) -> bool:
        if self.ctx == "office" or locate(original) is None:
            return False
        row = self.read_row(original, text, indent)
        if row is None:
            return False
        if self.area == "schedule":
            self.add_row(row)
            return True
        self.loose.append(row)
        self.row = row
        if len([r for r in self.loose if self.is_topic_row(r)]) >= 4 and not NOT_CLASS_HEADING.search(
            self.last_heading
        ):
            earlier_rows = self.loose
            self.start_area()
            for earlier in earlier_rows:
                earlier.block = self.block
                self.rows.append(earlier)
        return True

    def read_row(self, original: str, text: str, indent: int) -> Row | None:
        body = original
        found = locate(body)
        if found is None:
            return None
        prefix, first = found
        dates = [first[0]]
        end = first.end()
        while True:
            link = DATE_LIST_NEXT.match(body, end)
            nxt = DATE_PATTERN.match(body, link.end()) if link else None
            if not nxt:
                break
            dates.append(nxt[0])
            end = nxt.end()
        row = Row(self.page_number, self.page.ocr, text[:200], dates, block=self.block)
        row.uncertain = any(any(d in box for box in self.page.uncertain) for d in dates)
        row.boxes = self.page.uncertain if self.page.ocr else ()
        if prefix["weekof"]:
            row.unresolved = "Week-of rows name a week, not class days; use the weekly pattern or add the days"
        if RANGE_AFTER.match(body[end:]):
            row.unresolved = "Date ranges cannot be reduced to one class day"
        dow = prefix["dow"]
        rest = body[end:]
        after = DOW_AFTER.match(rest)
        if after:
            dow = dow or after["dow"]
            rest = rest[after.end() :]
            end += after.end()
        if dow:
            row.weekday = DAY_INDEX.get(dow[:3].lower())
        base = indent + end
        self.read_cells(row, rest, base)
        row.rest = rest.strip(" |:-–—")
        return row

    def read_cells(self, row: Row, rest: str, base: int) -> None:
        cells = split_cells(rest, base)
        topic_col, notes_col = self.columns if self.columns else (None, None)
        if cells and topic_col is not None and notes_col is not None:
            topic_cells = [c for c in cells if c[0] < notes_col - 3]
            notes = [c[1] for c in cells if c[0] >= notes_col - 3]
        else:
            topic_cells, notes = cells[:1], [c[1] for c in cells[1:]]
        row.topic = topic_cells[0][1] if topic_cells else ""
        row.topic_col = topic_cells[0][0] if topic_cells else (cells[0][0] if cells else None)
        row.notes_col = notes_col if notes_col is not None else (cells[1][0] if len(cells) > 1 else None)
        row.notes = notes
        row.cancel = self.cancel_next or bool(CANCEL.search(row.topic + " " + " ".join(notes)))
        self.cancel_next = False

    def add_row(self, row: Row) -> None:
        self.rows.append(row)
        self.row = row

    @staticmethod
    def is_topic_row(row: Row) -> bool:
        title, deadline_only = clean_title(row.topic)
        return bool(title) and not deadline_only and not row.cancel and not is_exam(row.topic)

    # ---- lines that are not rows ----------------------------------------------------------------------
    def other_line(self, original: str, text: str, indent: int) -> None:
        if self.area == "schedule":
            if CANCEL.search(text) and not DATE_PATTERN.search(text):
                self.cancel_next = True
                return
            row = self.row
            if row is not None and not self.gap and self.continues(row, original, text, indent):
                return
            if self.gap or looks_like_heading(text):
                self.area, self.row = "", None
                self.last_heading = text
            return
        if self.loose and not self.continues_loose(original, text, indent):
            self.loose = []
        self.last_heading = text if looks_like_heading(text) or self.gap else self.last_heading

    def continues_loose(self, original: str, text: str, indent: int) -> bool:
        return bool(self.row and not self.gap and self.continues(self.row, original, text, indent))

    def continues(self, row: Row, original: str, text: str, indent: int) -> bool:
        """Attach a wrapped line to the previous row's topic (or notes) cell by its column."""
        notes_col, topic_col = self.note_column(row), row.topic_col
        cells = split_cells(original.strip(), indent)
        if not cells:
            return False
        if indent == 0 and (topic_col is None or topic_col > 3):
            if row.topic and flush_continuation(row.topic, text):
                row.topic = row.topic + " " + text
                return True
            return False
        if notes_col is not None:
            notes = [c[1] for c in cells if c[0] >= notes_col - 3]
            topic = [c[1] for c in cells if (topic_col is None or c[0] >= topic_col - 3) and c[0] < notes_col - 3]
        else:
            notes, topic = [], [cells[0][1]] if topic_col is None or cells[0][0] >= topic_col - 3 else []
        if not (topic or notes):
            return False
        row.topic = " ".join([row.topic, *topic]).strip()
        row.notes.extend(notes)
        return True

    def note_column(self, row: Row) -> int | None:
        return self.columns[1] if self.columns else row.notes_col

    # ---- weekly class patterns --------------------------------------------------------------------------
    def weekly(self, text: str) -> bool:
        text = cut_exam(text)
        lead = split_lead(text)
        if lead:
            label, rest = lead
            self.flush_pending("new label")
            self.ctx = ""
            self.label = label
            self.block_lines = [text]
            self.block_open = True
            self.after_complete = False
            self.weekly_slots(rest, label, text)
            return True
        if self.ctx == "office":
            return False
        if self.block_open and not DATE_PATTERN.search(text):
            if self.continues_block(text):
                self.block_lines = (self.block_lines + [text])[-3:]
                self.weekly_slots(text, self.label, " ".join(self.block_lines))
                return True
            self.flush_pending("block end")
            self.block_open = False
        trailing = TRAILING_KIND.search(text)
        if trailing and DAY_LIST.match(text) and slots_in(text)[0] and not DATE_PATTERN.search(text):
            kind = trailing["kind"].capitalize()
            self.weekly_slots(text[: trailing.start()], "Lecture" if kind == "Lecture" else kind, text)
            return True
        return False

    def continues_block(self, text: str) -> bool:
        if re.search(r"\b(?:due|submit|quiz|homework|exam)\b", text, re.I) or len(text) > 90:
            return False
        starts_with_item = bool(
            DAY_LIST.match(text)
            or re.match(r"(?:every|each)\b|\d{1,2}(?::\d{2})?\s*(?:[ap]\.?m\.?)?\s*[-–—]", text, re.I)
        )
        if self.pending_text:
            return bool(slots_in(self.pending_text + " " + text)[0] or slots_in(text)[1] or starts_with_item)
        if not self.after_complete:
            return bool(slots_in(text)[0] or slots_in(text)[1])
        return starts_with_item and bool(slots_in(text)[0])

    def weekly_slots(self, rest: str, label: str, context: str) -> None:
        joined = (self.pending_text + " " + rest).strip() if self.pending_text else rest
        self.pending_text = ""
        slots: list[Slot] = []
        leftover: tuple[int, ...] = ()
        piece = joined
        for piece_label, piece in split_by_kind(joined, label):  # "Lecture MWF 9-10, Lab Th 2-4"
            found_slots, leftover = slots_in(piece)
            for slot in found_slots:
                self.add_pattern(piece_label, slot, context)
            slots += found_slots
            label = piece_label
        if leftover:
            found = DAY_LIST.search(piece)
            self.pending_text = piece[found.start() :] if found else ""
            self.pending_label, self.pending_context = label, context
        self.after_complete = bool(slots) and not leftover

    def drop_pending(self) -> None:
        self.pending_text = ""
        self.block_open = False
        self.block_lines = []

    def flush_pending(self, why: str) -> None:
        if not self.pending_text:
            return
        slots, leftover = slots_in(self.pending_text)
        self.pending_text = ""
        if leftover and not slots:
            slot = Slot(leftover, None, None)
            self.add_pattern(self.pending_label, slot, " ".join(self.block_lines) or self.pending_context)
        self.block_open = False

    def add_pattern(self, label: str, slot: Slot, context: str) -> None:
        evidence = Evidence(
            self.source_id,
            self.page_number,
            context[:1200],
            self.page.ocr,
            "Weekday notation: " + (slot.note or "as written"),
        )
        self.patterns.append(MeetingPattern(label, slot.weekdays, slot.start, slot.end, evidence))
        for found in (*TIME_RANGE.finditer(context), *TIME_SINGLE.finditer(context)):
            if note := foreign_zone_note(context, found.end(), self.tz, self.year):
                self.warnings.append(f"{note} ({context[:60]})")
                break
        if ALTERNATING.search(context):
            self.warnings.append(
                "Alternating weeks (every other week) cannot be scheduled automatically; "
                "review every proposed date: " + context[:100]
            )
        if not slot.start and not slot.end:
            self.warnings.append(slot.note or "Missing class times; supply them during review")
        elif not (slot.start and slot.end):
            self.warnings.append("Class time needs an explicit start and end; correct it before adding meetings")
        elif slot.note and not slot.note.startswith("Weekday range"):
            self.warnings.append(slot.note)

    # ---- result -----------------------------------------------------------------------------------------
    def finish(self) -> MeetingProposal | None:
        patterns = merge_patterns(self.patterns)
        sessions, excluded, warnings, dated = self.resolve_rows(patterns)
        if self.shifted:
            warnings.append(
                f"{len(self.shifted)} class date(s) without a year ({', '.join(self.shifted[:3])}...) were placed in "
                f"{self.year + 1}: January-May dates in a Fall term, or dates after an autumn date, belong to the "
                "next year; check them"
            )
        if not patterns and not dated:
            return None
        return MeetingProposal(
            self.source_id,
            self.course_id,
            tuple(patterns),
            tuple(dict.fromkeys(sessions)),
            tuple(sorted(excluded)),
            dated,
            tuple(dict.fromkeys([*self.warnings, *warnings])),
        )

    def resolve_rows(self, patterns: list[MeetingPattern]) -> tuple[list[DatedSession], set[str], list[str], bool]:
        orders = infer_orders(self.rows)
        class_days = {d for p in patterns for d in p.weekdays}
        sessions: list[DatedSession] = []
        excluded: set[str] = set()
        warnings: list[str] = []
        total = 0
        for row in self.closed:
            excluded.update(self.row_days(row, orders.get(row.block), class_days, warnings))
        for row in self.rows:
            title, deadline_only = clean_title(row.topic, row.boxes if row.ocr else None)
            exam = is_exam(row.topic)
            noisy = (
                row.ocr
                and not deadline_only
                and not exam
                and bool(clean_title(row.topic)[0])
                and (not title or textclean.is_noise_title(title))
            )
            if noisy and DEADLINE.search(row.rest):
                continue  # a torn fragment of a due line, not a class topic
            if row.cancel:
                pass
            elif deadline_only or (not title and not exam and not noisy):
                continue
            total += 1
            days = self.row_days(row, orders.get(row.block), class_days, warnings)
            if not days:
                continue
            if row.cancel or exam:
                excluded.update(days)
                continue
            start, end, time_note = times(DUE_CLAUSE.sub(" ", row.rest) if DEADLINE.search(row.rest) else row.rest)
            note = f"Dates {', '.join(row.raw_dates)} read from the schedule row"
            if noisy:
                note += "; title was mostly OCR noise, so a generic class title is used"
            evidence = Evidence(self.source_id, row.page, row.line[:1200], row.ocr, note)
            for day in days:
                weekday = DAY_NAMES[date.fromisoformat(day).weekday()][:3]
                sessions.append(
                    DatedSession(day, f"{FALLBACK_TITLE} ({weekday})" if noisy else title[:180], start, end, evidence)
                )
            if time_note:
                warnings.append(time_note + ": " + row.line[:160])
        return self.conclude(patterns, merge_same_day(sessions), excluded, warnings, total)

    @staticmethod
    def conclude(
        patterns: list[MeetingPattern],
        sessions: list[DatedSession],
        excluded: set[str],
        warnings: list[str],
        total: int,
    ) -> tuple[list[DatedSession], set[str], list[str], bool]:
        """Trust the dated schedule only when most of its rows could be read; otherwise fall back to the pattern."""
        resolved = len(sessions) + len(excluded)
        rows_resolved = len({(s.evidence.page, s.evidence.context) for s in sessions}) + len(excluded)
        share_ok = total and rows_resolved >= 0.5 * total
        if sessions and (share_ok or not patterns):
            if not share_ok:
                warnings.append(f"Only {rows_resolved} of {total} schedule rows could be read; check every date")
            return fill_from_pattern(patterns, sessions, excluded, warnings), excluded, warnings, True
        if total and patterns and resolved < 0.5 * total:
            warnings.append(
                f"Only {rows_resolved} of {total} schedule rows could be read, so the weekly pattern is "
                "proposed; correct the dates or add the missing classes manually"
            )
        return [], excluded, warnings, False

    def row_days(self, row: Row, order: str | None, class_days: set[int], warnings: list[str]) -> list[str]:
        if row.unresolved:
            warnings.append(f"Unresolved schedule row: {row.line[:160]}; {row.unresolved}")
            return []
        days: list[str] = []
        for raw in row.raw_dates:
            day, note = self.resolve(raw, row, order, class_days)
            if not day:
                warnings.append(f"Unresolved schedule date: {row.line[:160]}; {note}")
                return []
            matches = row.weekday is None or date.fromisoformat(day).weekday() == row.weekday
            if row.uncertain and not (row.weekday is not None and matches):
                warnings.append(
                    f"Low-confidence OCR on schedule date {raw}, so it is left unresolved; add it "
                    f"manually or check the source: {row.line[:120]}"
                )
                return []
            if not matches and row.weekday is not None:
                warnings.append(
                    f"{DAY_NAMES[row.weekday]} does not match {day} "
                    f"({DAY_NAMES[date.fromisoformat(day).weekday()]}); check the year: {row.line[:120]}"
                )
            if row.uncertain:
                warnings.append(
                    f"Low-confidence OCR on schedule date {raw}; the weekday agrees, but check it: {row.line[:100]}"
                )
            days.append(day)
        return days

    def resolve(self, raw: str, row: Row, order: str | None, class_days: set[int]) -> tuple[str | None, str]:
        """The row's date; a year-less date follows the course term (January in a Fall term is next year)."""
        day, note = self.resolve_in(raw, row, order, class_days, self.year)
        if not day or EXPLICIT_YEAR.search(raw):
            return day, note
        year = self.year_for(int(day[5:7]))
        if year == self.year:
            return day, note
        moved, moved_note = self.resolve_in(raw, row, order, class_days, year)
        if moved:
            self.shifted.append(raw)
        return (moved, moved_note) if moved else (day, note)

    def year_for(self, month: int) -> int:
        """The year of a year-less date: next year for January-May in a Fall term or after an autumn date."""
        shift = self.rolled
        if self.years.fall:
            shift = month <= 5
        elif self.years.last_month is not None and self.years.last_month >= 10 and month <= 3:
            self.rolled = shift = True
        self.years.last_month = month
        return self.year + (1 if shift else 0)

    def resolve_in(
        self, raw: str, row: Row, order: str | None, class_days: set[int], year: int
    ) -> tuple[str | None, str]:
        day, note = parse_date(raw, year)
        if day or note != "Ambiguous month/day order":
            return day, note
        match = SLASH.fullmatch(raw)
        if not match:
            return day, note
        first, second = int(match[1]), int(match[2])
        candidates: dict[str, str] = {}
        for kind, month, number in (("mdy", first, second), ("dmy", second, first)):
            try:
                candidates[kind] = date(int(match[3] or year), month, number).isoformat()
            except ValueError:
                continue
        if order in candidates:
            return candidates[order], ""
        weekdays = {row.weekday} if row.weekday is not None else class_days
        fits = [d for d in candidates.values() if date.fromisoformat(d).weekday() in weekdays] if weekdays else []
        if len(fits) == 1:
            return fits[0], ""
        return None, "Ambiguous month/day order; no weekday or day above 12 settles it"


def split_cells(text: str, base: int) -> list[tuple[int, str]]:
    """Cells of a table line (split at 2+ spaces or a pipe) with the page column each starts at."""
    cells: list[tuple[int, str]] = []
    start = 0
    for match in [*CELLS.finditer(text), None]:
        piece = text[start : match.start() if match else len(text)]
        stripped = piece.strip(" :-–—|")
        if stripped:
            cells.append((base + start + len(piece) - len(piece.lstrip()), stripped))
        if match:
            start = match.end()
    return cells


def locate(body: str) -> tuple[re.Match[str], re.Match[str]] | None:
    """Split a row into its leading number/weekday prefix and its first date; None when it is not date-first."""
    head = PREFIX.match(body)
    starts = [head.end()] if head and head.end() else []
    for pos in (*starts, 0):
        date_match = DATE_PATTERN.match(body, pos)
        if date_match:
            prefix = PREFIX.match(body[:pos]) if pos else PREFIX.match("")
            if prefix and prefix.end() == pos:
                return prefix, date_match
    return None


def header_columns(text: str, indent: int) -> tuple[int, int] | None:
    """Column of the topic heading and of the heading after it, when they are far enough apart to trust."""
    words = [(m.start() + indent, m[0]) for m in re.finditer(r"\S+", text)]
    for i, (col, word) in enumerate(words):
        if re.fullmatch(r"(?i)topics?|lecture|subject|title|content", word) and i + 1 < len(words):
            if words[i + 1][0] - col >= 12:
                return col, words[i + 1][0]
    return None


def flush_continuation(topic: str, text: str) -> bool:
    """A flush-left line that clearly finishes the topic above it (unbalanced bracket, lowercase start)."""
    return (
        topic.count("(") > topic.count(")")
        or text[:1].islower()
        or bool(re.search(r"(?:\b(?:and|or|of|the|to|for|with|in)|[,:])$", topic))
    )


def looks_like_heading(text: str) -> bool:
    words = text.split()
    return 0 < len(words) <= 8 and not re.search(r"[.!?]$|\d", text) and text[:1].isupper()


def cut_exam(text: str) -> str:
    """The final-exam clause beside meeting times is not a class time."""
    return re.split(r"\b(?:final exam|midterm|exam)\b", text, maxsplit=1, flags=re.I)[0].strip()


def is_exam(text: str) -> bool:
    for match in EXAM.finditer(text):
        before, after = text[: match.start()], text[match.end() :]
        if not NOT_EXAM.search(before) and not NOT_EXAM_AFTER.match(after):
            return True
    return False


FALLBACK_TITLE = "Class"
FALLBACK_TITLE_RE = re.compile(FALLBACK_TITLE + r" \([A-Z][a-z]{2}\)")
NUMBERED_WORK = re.compile(rf"(?:{WORK_NOUN}\s*#?\d+[a-z]?\s*)+", re.I)


def clean_title(topic: str, ocr_boxes: tuple[str, ...] | None = None) -> tuple[str, bool]:
    """Topic text without clock times or due notes; True when nothing but a deadline remains.

    `ocr_boxes` (the page's low-confidence OCR boxes) switches on the OCR clean-up: those boxes,
    URL fragments, torn brackets and numbered work phrases ("Essay 3", reported as deadlines) are dropped.
    """
    text = DUE_PAREN.sub("", topic)
    text = CLOCK.sub(" ", text)
    cleaned = DUE_CLAUSE.sub(" ", text) if DEADLINE.search(text) else text
    cleaned = re.sub(r"\s*[,;:]+\s*(?=\.)", "", re.sub(r"\s+", " ", cleaned)).strip(" ;,:-–—|·")
    if ocr_boxes is not None and cleaned:
        cleaned = textclean.clean_ocr_title(cleaned, ocr_boxes)
        parts = re.split(r"\s*[;,]\s*", cleaned)
        kept = [part for part in parts if not NUMBERED_WORK.fullmatch(part.strip())]
        if len(kept) < len(parts):
            cleaned = ", ".join(part for part in kept if part)
            if not cleaned:
                return "", True
    deadline_only = bool(DEADLINE.search(text)) and not re.search(r"[A-Za-z]{3}", cleaned)
    if ocr_boxes is not None and DEADLINE.search(text) and textclean.is_noise_title(cleaned):
        return "", True  # what is left of a due line is a torn fragment, not a class topic
    return ("" if deadline_only else cleaned), deadline_only


def merge_same_day(sessions: list[DatedSession]) -> list[DatedSession]:
    """One session per day: a second row on the same day adds its title (and a missing time) to the first."""
    by_day: dict[str, DatedSession] = {}
    for session in sessions:
        kept = by_day.get(session.day)
        if kept is None:
            by_day[session.day] = session
            continue
        title = kept.title if session.title in kept.title else f"{kept.title}; {session.title}"
        by_day[session.day] = replace(
            kept, title=title[:180], start=kept.start or session.start, end=kept.end or session.end
        )
    return list(by_day.values())


MAX_FILL_GAP = 21
MIN_PATTERN_SHARE = 0.6  # share of dated rows that must fall on a pattern's weekdays before it is filled


def inside_short_gap(days: list[str], day: date) -> bool:
    """True when the dated rows just before and after `day` are close enough that a row is likely missing."""
    index = bisect.bisect_left(days, day.isoformat())
    if index == 0 or index == len(days):
        return False
    before, after = date.fromisoformat(days[index - 1]), date.fromisoformat(days[index])
    return (after - before).days <= MAX_FILL_GAP


def fill_from_pattern(
    patterns: list[MeetingPattern], sessions: list[DatedSession], excluded: set[str], warnings: list[str]
) -> list[DatedSession]:
    """Add the weekly-pattern class days that the dated rows do not mention (and no no-class row removes).

    Only days between two dated rows at most `MAX_FILL_GAP` days apart are filled (a longer gap is a term
    break). Each filled day is named "Class (Tue)" and the review warning lists some of them, so a missing
    holiday row is visible rather than silently becoming a class.
    """
    if not patterns or not sessions:
        return sessions
    days = sorted(s.day for s in sessions)
    first, last = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
    taken = set(days) | excluded
    added: list[DatedSession] = []
    seen_weekdays = [date.fromisoformat(day).weekday() for day in days]
    for pattern in patterns:
        if sum(w in pattern.weekdays for w in seen_weekdays) < MIN_PATTERN_SHARE * len(seen_weekdays):
            continue  # the dated rows are not this pattern's days (another section, a lab); do not invent its classes
        evidence = replace(pattern.evidence, inference="Added from the weekly pattern: the dated schedule has no row")
        for offset in range((last - first).days + 1):
            day = first + timedelta(days=offset)
            if day.weekday() in pattern.weekdays and day.isoformat() not in taken and inside_short_gap(days, day):
                taken.add(day.isoformat())
                title = f"{FALLBACK_TITLE} ({DAY_NAMES[day.weekday()][:3]})"
                added.append(DatedSession(day.isoformat(), title, pattern.start, pattern.end, evidence))
    if added:
        sample = ", ".join(f"{date.fromisoformat(s.day):%b} {date.fromisoformat(s.day).day}" for s in added[:4])
        warnings.append(
            f"{len(added)} class day(s) on the weekly pattern have no row in the dated schedule ({sample}"
            f"{'...' if len(added) > 4 else ''}); they are proposed as '{FALLBACK_TITLE} (Day)'. "
            "Remove any that are holidays or cancelled."
        )
    return sorted([*sessions, *added], key=lambda s: s.day) if added else sessions


def infer_orders(rows: list[Row]) -> dict[int, str]:
    """Per schedule block: month-first when some slash date has a second part above 12, day-first for the reverse."""
    seen: dict[int, set[str]] = {}
    for row in rows:
        for raw in row.raw_dates:
            match = SLASH.fullmatch(raw)
            if match:
                if int(match[2]) > 12:
                    seen.setdefault(row.block, set()).add("mdy")
                elif int(match[1]) > 12:
                    seen.setdefault(row.block, set()).add("dmy")
    return {block: next(iter(kinds)) for block, kinds in seen.items() if len(kinds) == 1}


def merge_patterns(patterns: list[MeetingPattern]) -> list[MeetingPattern]:
    """One pattern per label and time; same-time days (T 3-4:15; R 3-4:15) join, generic duplicates fold away."""
    merged: dict[tuple[str, str | None, str | None], MeetingPattern] = {}
    for pattern in patterns:
        key = (pattern.label, pattern.start, pattern.end)
        old = merged.get(key)
        if old is None:
            merged[key] = pattern
        else:
            days = tuple(sorted({*old.weekdays, *pattern.weekdays}))
            merged[key] = MeetingPattern(old.label, days, old.start, old.end, old.evidence)
    result = list(merged.values())
    specific = {(p.weekdays, p.start, p.end) for p in result if p.label != "Class"}
    return [p for p in result if p.label != "Class" or (p.weekdays, p.start, p.end) not in specific]


def extract_meetings(
    pages: list[Page], course_id: str, source_id: str, year: int, tz: str | None = None, term: str = ""
) -> MeetingProposal | None:
    """Require class context. Office-hour context cannot supply days or times.

    A time zone written after a class time (`09:00-10:15 Pacific`) is not converted; it adds a warning
    unless it is the course zone `tz`.
    """
    return Scanner(pages, course_id, source_id, year, tz, term).run()


class MeetingTimeError(ValueError):
    """A proposed class time that cannot exist on one date (a daylight-saving gap or fold)."""

    def __init__(self, day: str, clock: str, reason: str) -> None:
        super().__init__(f"The class on {day} at {clock} cannot be scheduled: {reason.lower()}.")
        self.day, self.clock = day, clock


def dropped_sessions(proposal: MeetingProposal, first: date, last: date, exclusions: set[str]) -> tuple[int, int]:
    """Dated rows outside the confirmed range, and dated rows inside it that an exclusion removes."""
    if not proposal.dated:
        return 0, 0
    omitted = set(proposal.excluded) | exclusions
    outside = sum(not first.isoformat() <= s.day <= last.isoformat() for s in proposal.sessions)
    excluded = sum(first.isoformat() <= s.day <= last.isoformat() and s.day in omitted for s in proposal.sessions)
    return outside, excluded


def _check_expansion(
    proposal: MeetingProposal, course: Course, weekdays: tuple[int, ...], first: date, last: date, exclusions: set[str]
) -> None:
    if proposal.course_id != course.id:
        raise ValueError("Meeting proposal belongs to another course")
    if not 1 <= first.year <= last.year <= 9998 or last < first or (last - first).days >= MAX_SEMESTER_DAYS:
        raise ValueError(f"Choose an inclusive semester range of at most {MAX_SEMESTER_DAYS} days")
    if not weekdays or any(d not in range(7) for d in weekdays):
        raise ValueError("Confirm valid weekdays before generating meetings")
    for value in exclusions:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError("Use YYYY-MM-DD for each exclusion")
        if not first.isoformat() <= value <= last.isoformat():
            raise ValueError("Each extra exclusion must be within the confirmed semester")


def _weekly_sessions(
    proposal: MeetingProposal,
    pattern: MeetingPattern | None,
    generic: str,
    weekdays: tuple[int, ...],
    first: date,
    last: date,
) -> tuple[DatedSession, ...]:
    """Every date in the range on a confirmed weekday, for a proposal that has a pattern but no dated rows."""
    context = (pattern or proposal.patterns[0]).evidence
    return tuple(
        DatedSession((first + timedelta(days=n)).isoformat(), generic, None, None, context)
        for n in range((last - first).days + 1)
        if (first + timedelta(days=n)).weekday() in weekdays
    )


def expand_meetings(
    proposal: MeetingProposal,
    course: Course,
    weekdays: tuple[int, ...],
    start: str,
    end: str,
    first: date,
    last: date,
    exclusions: set[str],
    reminder: int = 15,
    pattern: MeetingPattern | None = None,
) -> tuple[WorkItem, ...]:
    """Generate a finite reviewed proposal; confirmation also validates DST/reminders."""
    _check_expansion(proposal, course, weekdays, first, last, exclusions)
    omitted = set(proposal.excluded) | exclusions
    items: list[WorkItem] = []
    generic = (pattern.label if pattern else "") or "Class"
    sessions = (
        proposal.sessions if proposal.dated else _weekly_sessions(proposal, pattern, generic, weekdays, first, last)
    )
    seen: set[tuple[str, str, str]] = set()
    for session in sessions:
        if not first.isoformat() <= session.day <= last.isoformat() or session.day in omitted:
            continue
        begin, finish = session.start or start, session.end or end
        key = (session.day, begin, finish)
        if key in seen:
            continue
        seen.add(key)
        evidence = Evidence(
            proposal.source_id,
            session.evidence.page,
            session.evidence.context,
            session.evidence.ocr,
            f"{session.evidence.inference}; user reviewed semester {first} through {last}, weekdays {'/'.join(DAY_NAMES[d][:3] for d in sorted(weekdays)) or 'dated rows'}, times {start}-{end}, exclusions {', '.join(sorted(omitted)) or 'none'}",
        )
        fallback = FALLBACK_TITLE_RE.fullmatch(session.title)
        title = (
            session.title
            if fallback or (session.title == generic and not proposal.dated)
            else "Class: " + session.title
        )
        item = WorkItem(
            new_id(),
            course.id,
            title,
            kind="meeting",
            day=session.day,
            start=begin,
            end=finish,
            all_day=False,
            date_status="needs_review",
            reminder_minutes=reminder,
            evidence=(evidence,),
        )
        try:
            confirm(item, course)  # Validate the exact eventual representation; return drafts for preview.
        except ValueError as error:
            raise MeetingTimeError(session.day, f"{begin}-{finish}", str(error)) from error
        items.append(item)
    return tuple(sorted(items, key=lambda item: (item.day or "", item.start or "")))
