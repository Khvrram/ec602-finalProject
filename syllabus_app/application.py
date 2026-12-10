"""Local workflows: import proposals, deliberate merges, editing and weekly lists."""

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
import hashlib
from pathlib import Path
import re

from syllabus_app.sources import ReadCancelled, ReadProgress, read_file
from syllabus_app.domain import (
    Course,
    Evidence,
    Kind,
    MeetingProposal,
    Page,
    Source,
    WorkItem,
    clean_text,
    confirm,
    day_start,
    local_instant,
    new_id,
    revise,
    zone,
)
from syllabus_app.extraction import extract
from syllabus_app.meetings import extract_meetings
from syllabus_app.store import Store
from syllabus_app.sync import stale_event_message


ENGLISH_WORDS = frozenset(
    "the and of to in is for on due will be are with this that you your by at as from or an it not all no if please "
    "class lecture exam quiz homework assignment week test paper report date".split()
)
FOREIGN_WORDS = frozenset(
    "de la el los las del por para que con una le les des du et est der die das und nicht ist il di che per "
    "em os um uma não são ein eine von mit auf sind wird nach bei oder auch zu".split()
)
LANGUAGE_NOTE = (
    "This text does not look like English, and dates in other languages are not recognized. "
    "Add its deadlines by hand (Import / Add work > Add manually) or paste an English translation."
)


def language_note(pages: list[Page]) -> str | None:
    """A hint when a text with enough words is probably not English (the extractor reads English only)."""
    text = " ".join(page.text for page in pages)
    letters = [c for c in text if c.isalpha()]
    # CJK, Cyrillic, Arabic and similar scripts have no spaces or no Latin words to count.
    other_script = sum(ord(c) >= 0x370 and not 0x1E00 <= ord(c) <= 0x1EFF for c in letters)
    if len(letters) >= 8 and other_script >= 0.3 * len(letters):
        return LANGUAGE_NOTE
    words = [w.casefold() for w in re.findall(r"[^\W\d_]{2,}", text)]
    if len(words) < 4:
        return None
    english = sum(w in ENGLISH_WORDS for w in words) / len(words)
    foreign = sum(w in FOREIGN_WORDS for w in words) / len(words)
    accented = sum(not c.isascii() for c in letters) / max(len(letters), 1)
    return LANGUAGE_NOTE if english < 0.1 and (foreign >= 0.15 or accented >= 0.05) else None


def import_pages(store: Store, course: Course, name: str, content: bytes, pages: list[Page]) -> Source:
    digest = hashlib.sha256(content).hexdigest()
    existing = store.find_source(course.id, digest)
    if existing:
        store.require_active_source(existing.id)
    if existing and store.meeting_scan_complete(existing.id):
        return existing
    source_id = existing.id if existing else new_id()
    result = extract(pages, course.id, source_id, course.year, course.term, course.timezone)
    page_notes = tuple(note for page in pages for note in page.notes)
    hint = language_note(pages)
    source = Source(
        source_id,
        course.id,
        digest,
        clean_text(name),
        1,
        tuple(p.ocr for p in pages),
        tuple(dict.fromkeys((*page_notes, *result.warnings, *([hint] if hint else [])))),
    )
    meetings = extract_meetings(pages, course.id, source_id, course.year, course.timezone, course.term)
    # Persist a completed scan even when no meetings were found; repeat imports avoid OCR.
    meetings = meetings or MeetingProposal(source_id, course.id, (), (), (), False)
    return store.import_candidates(source, result.items, meetings)


def normalize_pasted(text: str) -> str:
    """Same words, same identity: newline style, run-on spaces and edge blank lines do not matter."""
    pages = []
    for page in text.replace("\r\n", "\n").replace("\r", "\n").split("\f"):
        lines = [" ".join(line.split()) for line in page.split("\n")]
        pages.append("\n".join(lines).strip("\n"))
    return "\f".join(pages).strip()


def pasted_identity(text: str) -> bytes:
    """The bytes a pasted text is known by (lone surrogates replaced, layout ignored)."""
    text = "".join("\ufffd" if "\ud800" <= c <= "\udfff" else c for c in text)
    return normalize_pasted(text).encode()


def import_text(store: Store, course: Course, text: str, name: str = "Pasted announcement") -> Source:
    # Lone surrogates cannot be stored; replace them before hashing.
    text = "".join("\ufffd" if "\ud800" <= c <= "\udfff" else c for c in text)
    # Identity ignores layout; extraction still reads the text as pasted (with plain newlines).
    identity = pasted_identity(text)
    pages = [Page(t) for t in text.replace("\r\n", "\n").replace("\r", "\n").split("\f")]
    return import_pages(store, course, name, identity, pages)


def import_file(store: Store, course: Course, path: Path, progress: ReadProgress | None = None) -> Source:
    try:
        content = path.read_bytes()
        existing = store.find_source(course.id, hashlib.sha256(content).hexdigest())
        if existing:
            store.require_active_source(existing.id)
        if existing and store.meeting_scan_complete(existing.id):
            return existing
        pages = read_file(path, progress)
        # Refuse a file changed while OCR/read was running; evidence must match its hash.
        if path.read_bytes() != content:
            raise ValueError("The source changed while reading it; import again")
    except (ValueError, ReadCancelled):
        raise  # read_file explains its own failures; keep that specific message
    except Exception as error:  # A reader fault must never end the session.
        raise ValueError(
            "Could not read the source or run OCR. Choose a readable PDF/UTF-8 file or paste/add work manually."
        ) from error
    return import_pages(store, course, path.name, content, pages)


def selected_zone(store: Store) -> str | None:
    """Time zone of the selected calendar, when one is chosen and reports it."""
    target = store.setting("target")
    return target.get("timezone") if target else None


def confirm_item(store: Store, item: WorkItem, course: Course) -> WorkItem:
    """Confirm against the selected calendar so unrepresentable reminders fail now, not at Sync."""
    return confirm(item, course, selected_zone(store))


def add_manual(
    store: Store,
    course: Course,
    title: str,
    day: str | None = None,
    start: str | None = None,
    end: str | None = None,
    kind: Kind = "assignment",
    *,
    important: bool = False,
    tags: tuple[str, ...] = (),
    done: bool = False,
    reminder_minutes: int | None = None,
    reviewed: bool = False,
) -> WorkItem:
    source_id = new_id()
    item = WorkItem(
        new_id(),
        course.id,
        clean_text(title),
        kind=kind,
        day=day,
        start=start,
        end=end,
        all_day=start is None,
        date_status="needs_review" if day else "needs_date",
        important=important,
        tags=tags,
        done=done,
        reminder_minutes=reminder_minutes,
        evidence=(
            Evidence(
                source_id,
                None,
                f"User supplied: {title}; date {day or 'Needs date'}; time {start or 'all-day'} {end or ''}",
                inference="Manual entry; no source date inferred",
            ),
        ),
    )
    if reviewed and day:
        item = replace(confirm_item(store, item, course), revision=1)
    source = Source(source_id, course.id, hashlib.sha256(repr(item).encode()).hexdigest(), "Manual entry", 1, ())
    store.add_manual_item(item, source)
    return item


def suggested_matches(candidate: WorkItem, existing: list[WorkItem]) -> list[WorkItem]:
    """Titles are suggestions only. No fuzzy match is ever applied automatically."""

    def key(text: str) -> set[str]:
        return set(re.findall(r"\w+", text.casefold())) - {
            "project",
            "assignment",
            "the",
            "is",
            "due",
            "update",
            "correction",
        }

    wanted = key(candidate.title)
    return [
        item
        for item in existing
        if item.course_id == candidate.course_id
        and (
            item.title.casefold() == candidate.title.casefold()
            or bool(wanted and wanted == key(item.title))
            or (
                candidate.kind == item.kind == "exam"
                and exam_identity(candidate.title) is not None
                and exam_identity(candidate.title) == exam_identity(item.title)
            )
        )
    ]


def exam_identity(title: str) -> tuple[str, str] | None:
    """Recognize explicit exam labels; never equate different numbers or a final/midterm."""
    text = title.casefold()
    if re.search(r"\bfinal\b", text):
        return ("final", "") if re.fullmatch(r"\s*(?:the\s+)?final(?:\s+exam(?:ination)?)?\s*", text) else None
    number = re.fullmatch(r"\s*(?:exam(?:ination)?|midterm(?:\s+exam)?|test)\s*#?\s*(\d+)\s*", text)
    if number:
        return "numbered", str(int(number[1]))
    if re.fullmatch(r"\s*midterm(?:\s+exam(?:ination)?)?\s*", text):
        return "midterm", ""
    return None


@dataclass(frozen=True)
class MergeSuggestion:
    target: WorkItem
    accept_date: bool


def suggested_merge(candidate: WorkItem, existing: list[WorkItem]) -> MergeSuggestion | None:
    matches = suggested_matches(candidate, existing)
    if len(matches) != 1:
        return None
    target = matches[0]
    if target.review_status == "removed" or target.kind != candidate.kind:
        return None
    # An unnumbered "Exam" on two different dates is not a reliable identity.
    if (
        candidate.kind == "exam"
        and exam_identity(candidate.title) is None
        and candidate.day
        and target.day
        and candidate.day != target.day
    ):
        return None
    # Imported exact dates still need human confirmation. The merge remains a draft.
    return MergeSuggestion(target, not target.day and bool(candidate.day))


def save_correction(store: Store, previous: WorkItem, changed: WorkItem) -> WorkItem:
    changed, source = correction_evidence(previous, changed, "Manual correction")
    store.save_manual_revision(changed, previous, source)
    return changed


def correct_proposal(store: Store, previous: WorkItem, changed: WorkItem) -> WorkItem:
    changed, source = correction_evidence(previous, changed, "Manual proposal correction")
    store.correct_candidate(previous, changed, source)
    return changed


def accept_corrected_proposal(
    store: Store, candidate: WorkItem, changed: WorkItem, existing: WorkItem | None = None
) -> WorkItem:
    """Save one reviewed form and its merge/evidence in a single transaction."""
    previous = existing or candidate
    if previous.review_status == "removed":
        raise ValueError("Restore removed work before merging into it")
    if changed.id != previous.id or changed.course_id != previous.course_id:
        raise ValueError("An edit must retain the work's course and identity")
    evidence = tuple(dict.fromkeys((*previous.evidence, *candidate.evidence)))
    changed, source = correction_evidence(replace(previous, evidence=evidence), changed, "Manual proposal review")
    changed = replace(changed, revision=previous.revision + 1 if existing else 1)
    store.decide_candidate(candidate, changed, previous.revision if existing else None, correction=source)
    return changed


def correction_evidence(previous: WorkItem, changed: WorkItem, name: str) -> tuple[WorkItem, Source]:
    source_id = new_id()
    description = f"User supplied: {changed.title}; date {changed.day or 'Needs date'}; time {changed.start or 'all-day'} {changed.end or ''}"
    evidence = Evidence(source_id, None, description, inference="Manual correction; original evidence is retained")
    changed = replace(changed, evidence=(*previous.evidence, evidence))
    source = Source(source_id, changed.course_id, hashlib.sha256(repr(changed).encode()).hexdigest(), name, 1, ())
    return changed, source


def merge_candidate(store: Store, candidate: WorkItem, existing: WorkItem, accept_fields: bool) -> WorkItem:
    if existing.review_status == "removed":
        raise ValueError("Removed work cannot be restored by an import; restore and review it first")
    evidence = tuple(dict.fromkeys((*existing.evidence, *candidate.evidence)))
    changes: dict = {"evidence": evidence}
    if accept_fields and candidate.day:
        # Organization, title corrections and identity are deliberately preserved.
        # An undated proposal never replaces a saved date with nothing.
        sources = [e.source_id for e in (*candidate.evidence, *existing.evidence)]
        if (
            existing.day
            and sources
            and (existing.day, existing.start, existing.end) != (candidate.day, candidate.start, candidate.end)
        ):
            replaced = Evidence(
                sources[0],
                None,
                f"Accepted proposed date/time {candidate.day} {candidate.start or 'all-day'}",
                inference=f"Replaced saved date/time {existing.day} {existing.start or 'all-day'} {existing.end or ''}".strip(),
            )
            changes["evidence"] = (*evidence, replaced)
        changes.update(
            day=candidate.day,
            start=candidate.start,
            end=candidate.end,
            all_day=candidate.all_day,
            date_status=candidate.date_status,
            warnings=candidate.warnings,
        )
    merged = revise(existing, **changes)
    store.decide_candidate(candidate, merged, existing.revision)
    return merged


def reconfirmable(store: Store, course: Course) -> list[WorkItem]:
    """Dated work that was approved before an edit returned it to review."""
    return [i for i in store.items(course.id) if i.review_status == "draft" and i.date_status == "resolved" and i.day]


def reconfirm_work(store: Store, course: Course, items: list[WorkItem]) -> tuple[list[WorkItem], list[str]]:
    """Confirm previously reviewed, dated work again, keeping every date unchanged."""
    approved: list[tuple[WorkItem, int]] = []
    skipped: list[str] = []
    for item in items:
        try:
            approved.append((confirm_item(store, item, course), item.revision))
        except ValueError as error:
            skipped.append(f"{item.title}: {error}")
    store.save_items(approved)
    return [item for item, _ in approved], skipped


@dataclass(frozen=True)
class SyncFailure:
    item: WorkItem
    target: str
    message: str


@dataclass(frozen=True)
class WeekView:
    start: date
    end: date
    week: tuple[WorkItem, ...]
    overdue: tuple[WorkItem, ...]
    needs_dates: tuple[WorkItem, ...]
    sync_failures: tuple[SyncFailure, ...] = ()
    needs_review: tuple[WorkItem, ...] = ()
    warnings: tuple[str, ...] = ()


# Only deadlines can be overdue. Classes and special dates are calendar facts, not tasks.
OVERDUE_KINDS = ("assignment", "group", "exam")


def due_instant(item: WorkItem, course: Course) -> datetime:
    """When the work ends: its end time, or the start of a point deadline; all-day ends at midnight."""
    if item.day is None or (not item.all_day and item.start is None):
        raise ValueError("Work needs a date and, unless all-day, a start time")
    if item.all_day:
        return day_start((date.fromisoformat(item.day) + timedelta(days=1)).isoformat(), course.timezone)
    return local_instant(item.day, item.end or item.start or "00:00", course.timezone)


def _display_day(
    item: WorkItem, day: str, course: Course, timezone: str, warnings: list[str]
) -> tuple[date, datetime | None]:
    """The day shown in the viewer's zone and the due instant (None when the item's time cannot be read)."""
    display_day, due = date.fromisoformat(day), None
    try:
        due = due_instant(item, course)
        if not item.all_day:
            display_day = local_instant(day, item.start or "00:00", course.timezone).astimezone(zone(timezone)).date()
    except (ValueError, OverflowError) as error:  # OverflowError: a date at the very edge of the calendar
        # Keep the item visible in its own week instead of hiding it as undated.
        warnings.append(f"{item.title} ({day}): {error}")
    return display_day, due


def _sync_failures(store: Store) -> list[SyncFailure]:
    failures = []
    known = {item.id: item for item in store.items()}
    for item_id, target, mapping in store.mappings():
        if item_id not in known:
            continue
        item, outcome = known[item_id], mapping.get("outcome", "")
        if mapping.get("pending") or outcome.startswith(("retry", "conflict")):
            failures.append(SyncFailure(item, target, outcome))
        elif message := stale_event_message(item, mapping):
            failures.append(SyncFailure(item, target, message))
    return failures


def weekly_view(
    store: Store, now: datetime, timezone: str, selected_day: date | None = None, include_done: bool = True
) -> WeekView:
    if now.tzinfo is None:
        raise ValueError("Weekly review requires a timezone-aware clock")
    local = now.astimezone(zone(timezone))
    selected = selected_day or local.date()
    if not 2 <= selected.year <= 9998:
        raise ValueError("Choose a review week between years 2 and 9998")
    start = selected - timedelta(days=selected.weekday())
    end = start + timedelta(days=7)
    week, overdue, needs, review, warnings = [], [], [], [], []
    courses = {c.id: c for c in store.courses()}
    for item in store.items():
        if item.review_status == "removed" or (item.done and not include_done):
            continue
        if not item.day or item.date_status == "needs_date":
            needs.append(item)
            continue
        if item.course_id not in courses:
            warnings.append(f"{item.title}: its course could not be read, so the item is hidden here")
            continue
        course = courses[item.course_id]
        display_day, due = _display_day(item, item.day, course, timezone, warnings)
        if start <= display_day < end:
            week.append(item)
        if item.review_status == "draft":
            review.append(item)
        elif (
            due
            and item.kind in OVERDUE_KINDS
            and item.date_status == "resolved"
            and not item.done
            and due.astimezone(UTC) < now.astimezone(UTC)
        ):
            overdue.append(item)
    order = lambda i: (courses[i.course_id].name if i.course_id in courses else "", i.day or "", i.start or "", i.title)
    failures = _sync_failures(store)
    if note := store.unreadable_note():
        warnings.append(note)
    warnings.extend(store.upgrade_notes)
    return WeekView(
        start,
        end,
        tuple(sorted(week, key=order)),
        tuple(sorted(overdue, key=order)),
        tuple(sorted(needs, key=order)),
        tuple(sorted(failures, key=lambda f: order(f.item))),
        tuple(sorted(review, key=order)),
        tuple(warnings),
    )
