"""Interactive schedule review; calendar effects remain in the existing Sync flow."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, time
from typing import TYPE_CHECKING

from syllabus_app.domain import COLORS, MAX_REMINDER_MINUTES, WorkItem, confirm
from syllabus_app.meetings import DAY_NAMES, expand_meetings, parse_weekdays

if TYPE_CHECKING:
    from syllabus_app.terminal import Terminal


def review_meetings(ui: Terminal) -> None:
    course = ui.course()
    pending = ui.store.meeting_proposals(course.id)
    reviewed = [p for p in ui.store.meeting_proposals(course.id, include_reviewed=True) if p not in pending]
    proposals = pending + reviewed
    if not proposals:
        ui.say("No class times found in active syllabi. Import the correct syllabus, paste labeled lecture times, or add a meeting manually.")
        return
    labels = [f"{ui.store.source(p.source_id).name}, version {ui.store.source(p.source_id).version}: {'dated sessions' if p.dated else 'weekly fallback'}" + (" — previously reviewed; review again" if p in reviewed else "") for p in proposals]
    selected_source = ui.choose("Class schedule source", [*labels, *(["Discard a class schedule proposal"] if pending else [])])
    if selected_source == len(proposals):
        unwanted = pending[ui.choose("Choose the proposal to discard", labels[:len(pending)])]
        if ui.yes("Discard this proposal without changing saved classes or Google events"):
            ui.store.save_meetings(unwanted, (), ui.store.items(course.id), course)
        return
    proposal = proposals[selected_source]
    previously_reviewed = proposal in reviewed
    if previously_reviewed:
        ui.say("This schedule was reviewed or discarded before. Review it again below; existing class dates will not be duplicated.")
    for warning in proposal.warnings:
        ui.say("Check: " + warning)
    for pattern in proposal.patterns:
        ui.say(f"Class times: {', '.join(DAY_NAMES[d] for d in pattern.weekdays)} {pattern.start or '?'}–{pattern.end or '?'}; page {pattern.evidence.page}, OCR {pattern.evidence.ocr}\n  {pattern.evidence.context}")
    ui.say("Using dated sessions; weekly dates will not be added." if proposal.dated else "No dated class schedule found; weekly meetings are proposed.")
    ui.say("Check office hours were excluded. Holidays are not assumed from a university calendar. Existing sessions are retained; classes from a removed syllabus can be replaced.")
    first = ui.value("Confirm semester start (inclusive YYYY-MM-DD)", date.fromisoformat)
    last = ui.value("Confirm semester end (inclusive YYYY-MM-DD)", date.fromisoformat)
    ui.say("Source exclusions (canceled classes / exam sessions): " + (", ".join(proposal.excluded) or "none"))

    def parse_exclusions(text: str) -> set[str]:
        return set() if text == "-" else {date.fromisoformat(t.strip()).isoformat() for t in text.split(",")}

    exclusions = ui.value("Confirm extra holidays/cancellations: comma-separated YYYY-MM-DD, or - for none", parse_exclusions)
    reminder = ui.number("Class reminder minutes (-1 off)", -1, MAX_REMINDER_MINUTES, "15")
    selected = list(proposal.patterns)
    if proposal.dated and len(selected) > 1:
        selected = [selected[ui.choose("Choose the default class time for dated rows without their own time", [f"{p.label}: {', '.join(DAY_NAMES[d] for d in p.weekdays)} {p.start or '?'}–{p.end or '?'}" for p in selected])]]
    generated: list[WorkItem] = []
    for pattern in selected or [None]:
        if pattern and not proposal.dated and len(selected) > 1 and not ui.yes(f"Include {pattern.label} {', '.join(DAY_NAMES[d] for d in pattern.weekdays)} {pattern.start}–{pattern.end}", True):
            continue
        weekdays = ui.value("Confirm weekdays (R = Thursday; TR = Tuesday/Thursday)", parse_weekdays,
                            " ".join(DAY_NAMES[d] for d in pattern.weekdays) if pattern else None)

        def parse_clock(text: str) -> str:
            parsed = time.fromisoformat(text)
            if parsed.isoformat(timespec="minutes") != text:
                raise ValueError("Use HH:MM in 24-hour time")
            return text

        start = ui.value("Confirm class start HH:MM", parse_clock, pattern.start if pattern else None)
        end = ui.value("Confirm class end HH:MM", parse_clock, pattern.end if pattern else None)
        generated.extend(expand_meetings(proposal, course, weekdays, start, end, first, last, exclusions, reminder, pattern))
    existing = ui.store.items(course.id)
    new: list[WorkItem] = []
    seen: set[tuple[str | None, str | None, str | None]] = set()
    for item in generated:
        key = (item.day, item.start, item.end)
        if key in seen:
            continue
        seen.add(key)
        old = ui.store.meeting_conflicts(item, existing)
        if old:
            ui.say(f"RETAIN existing class on {item.day} overlapping {item.start}–{item.end}; the proposed session was not added. Review saved work for corrections/cancellations.")
            for saved in old:
                ui.say("  " + ui.label(saved))
            continue
        approved = replace(confirm(item, course), revision=1)
        new.append(approved)
    if not generated:
        ui.say("No sessions in that range after exclusions. Proposal remains pending; check the source, dates, and weekdays.")
        return
    reminder_label = "off" if reminder == -1 else f"{reminder} minutes before"
    ui.say(f"\n{course.name} | {course.timezone} | {COLORS[course.color]} | Reminder: {reminder_label}")
    ui.say("Date        Start–End    Class / source page (* = OCR)")
    for item in new:
        pages = ", ".join(f"{e.page}{'*' if e.ocr else ''}" for e in item.evidence)
        ui.say(f"{item.day}  {item.start}–{item.end}  {item.title} / p. {pages}")
    while True:
        answer = ui.class_decision(len(new))
        if answer in {"y", "yes"}:
            ui.store.save_meetings(proposal, tuple(new), existing, course, previously_reviewed=previously_reviewed)
            ui.say("Class sessions saved. Sync is still required to send them to Google Calendar.")
            return
        if answer in {"n", "no"}:
            return
        if answer == "details":
            for item in new:
                ui.show(item)
        else:
            ui.say("Choose yes, no, or details.")
