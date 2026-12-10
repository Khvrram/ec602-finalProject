"""Local workflows: import proposals, deliberate merges, editing and weekly lists."""

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
import hashlib
from pathlib import Path
import re

from pypdf.errors import PdfReadError
from pypdfium2 import PdfiumError
from rapidocr.ch_ppocr_det.utils import ResizeImgError as DetectionResizeError
from rapidocr.inference_engine.onnxruntime.main import ONNXRuntimeError
from rapidocr.utils.load_image import LoadImageError
from rapidocr.utils.process_img import ResizeImgError

from syllabus_calendar import read_file
from syllabus_app.domain import Course, Evidence, Kind, Source, WorkItem, clean_text, local_instant, new_id, revise, zone
from syllabus_app.extraction import Page, extract
from syllabus_app.meetings import MeetingProposal, extract_meetings
from syllabus_app.store import Store


def import_pages(store: Store, course: Course, name: str, content: bytes, pages: list[Page]) -> Source:
    digest = hashlib.sha256(content).hexdigest()
    existing = store.find_source(course.id, digest)
    if existing and store.meeting_scan_complete(existing.id):
        return existing
    source_id = existing.id if existing else new_id()
    result = extract(pages, course.id, source_id, course.year)
    source = Source(source_id, course.id, digest, clean_text(name), 1, tuple(p.ocr for p in pages), result.warnings)
    meetings = extract_meetings(pages, course.id, source_id, course.year)
    # Persist a completed scan even when no meetings were found; repeat imports avoid OCR.
    meetings = meetings or MeetingProposal(source_id, course.id, (), (), (), False)
    return store.import_candidates(source, result.items, meetings)


def import_text(store: Store, course: Course, text: str, name: str = "Pasted announcement") -> Source:
    return import_pages(store, course, name, text.encode(), [Page(t) for t in text.split("\f")])


def import_file(store: Store, course: Course, path: Path) -> Source:
    try:
        content = path.read_bytes()
        existing = store.find_source(course.id, hashlib.sha256(content).hexdigest())
        if existing and store.meeting_scan_complete(existing.id):
            return existing
        pages = [Page(p["text"], p["ocr"]) for p in read_file(path)]
        # Refuse a file changed while OCR/read was running; evidence must match its hash.
        if path.read_bytes() != content:
            raise ValueError("The source changed while reading it; import again")
    except (OSError, PdfReadError, PdfiumError, UnicodeError, RuntimeError,
            ONNXRuntimeError, LoadImageError, ResizeImgError, DetectionResizeError) as error:
        raise ValueError("Could not read the source or run OCR. Choose a readable PDF/UTF-8 file or paste/add work manually.") from error
    return import_pages(store, course, path.name, content, pages)


def add_manual(store: Store, course: Course, title: str, day: str | None = None, start: str | None = None, end: str | None = None, kind: Kind = "assignment") -> WorkItem:
    source_id = new_id()
    item = WorkItem(
        new_id(), course.id, clean_text(title), kind=kind,
        day=day, start=start, end=end, all_day=start is None,
        date_status="needs_review" if day else "needs_date",
        evidence=(Evidence(source_id, None, f"User supplied: {title}; date {day or 'Needs date'}; time {start or 'all-day'} {end or ''}", inference="Manual entry; no source date inferred"),),
    )
    source = Source(source_id, course.id, hashlib.sha256(repr(item).encode()).hexdigest(), "Manual entry", 1, ())
    store.import_candidates(source, (item,))
    store.decide_candidate(item, item)
    return item


def suggested_matches(candidate: WorkItem, existing: list[WorkItem]) -> list[WorkItem]:
    """Titles are suggestions only. No fuzzy match is ever applied automatically."""
    def key(text: str) -> set[str]:
        return set(re.findall(r"\w+", text.casefold())) - {"project", "assignment", "the", "is", "due", "update", "correction"}
    wanted = key(candidate.title)
    return [item for item in existing if item.course_id == candidate.course_id and (
        item.title.casefold() == candidate.title.casefold() or bool(wanted and wanted == key(item.title))
    )]


def save_correction(store: Store, previous: WorkItem, changed: WorkItem) -> WorkItem:
    changed, source = correction_evidence(previous, changed, "Manual correction")
    store.save_manual_revision(changed, previous, source)
    return changed


def correct_proposal(store: Store, previous: WorkItem, changed: WorkItem) -> WorkItem:
    changed, source = correction_evidence(previous, changed, "Manual proposal correction")
    store.correct_candidate(previous, changed, source)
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
    if accept_fields:
        # Organization, title corrections and identity are deliberately preserved.
        changes.update(day=candidate.day, start=candidate.start, end=candidate.end,
                       all_day=candidate.all_day, date_status=candidate.date_status, warnings=candidate.warnings)
    merged = revise(existing, **changes)
    store.decide_candidate(candidate, merged, existing.revision)
    return merged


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


def weekly_view(store: Store, now: datetime, timezone: str, selected_day: date | None = None, include_done: bool = True) -> WeekView:
    if now.tzinfo is None:
        raise ValueError("Weekly review requires a timezone-aware clock")
    local = now.astimezone(zone(timezone))
    selected = selected_day or local.date()
    if not 2 <= selected.year <= 9998:
        raise ValueError("Choose a review week between years 2 and 9998")
    start = selected - timedelta(days=selected.weekday())
    end = start + timedelta(days=7)
    week, overdue, needs = [], [], []
    courses = {c.id: c for c in store.courses()}
    for item in store.items():
        if item.review_status == "removed" or (item.done and not include_done):
            continue
        if not item.day or item.date_status == "needs_date":
            needs.append(item)
            continue
        course = courses[item.course_id]
        try:
            if item.all_day:
                display_day = date.fromisoformat(item.day)
                due = local_instant((display_day + timedelta(days=1)).isoformat(), "00:00", course.timezone)
            else:
                assert item.start is not None
                due = local_instant(item.day, item.start, course.timezone)
                display_day = due.astimezone(zone(timezone)).date()
        except ValueError:
            needs.append(item)
            continue
        if start <= display_day < end:
            week.append(item)
        if item.kind != "meeting" and item.date_status == "resolved" and not item.done and due.astimezone(UTC) <= now.astimezone(UTC):
            overdue.append(item)
    order = lambda i: (courses[i.course_id].name, i.day or "", i.start or "", i.title)
    failures = [SyncFailure(store.item(item_id), target, mapping["outcome"])
                for item_id, target, mapping in store.mappings()
                if mapping.get("pending") or mapping.get("outcome", "").startswith(("retry", "conflict"))]
    return WeekView(start, end, tuple(sorted(week, key=order)), tuple(sorted(overdue, key=order)),
                    tuple(sorted(needs, key=order)), tuple(sorted(failures, key=lambda f: order(f.item))))
