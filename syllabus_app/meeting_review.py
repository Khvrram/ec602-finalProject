"""Interactive schedule review; calendar effects remain in the existing Sync flow."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from typing import TYPE_CHECKING, Any

from syllabus_app.flow import Quiet, Step
from syllabus_app.domain import (
    COLORS,
    MAX_REMINDER_MINUTES,
    MAX_SEMESTER_DAYS,
    Course,
    MeetingPattern,
    MeetingProposal,
    WorkItem,
    confirm,
)
from syllabus_app.inputs import parse_clock, parse_day, parse_day_text
from syllabus_app.meetings import DAY_NAMES, MeetingTimeError, dropped_sessions, expand_meetings, parse_weekdays

if TYPE_CHECKING:
    from syllabus_app.terminal import Terminal


@dataclass(frozen=True)
class Slot:
    """The reviewed weekdays and times for one class pattern (or the default times for dated rows)."""

    pattern: MeetingPattern | None
    weekdays: tuple[int, ...]
    start: str
    end: str


def span(pattern: MeetingPattern) -> str:
    return f"{', '.join(DAY_NAMES[d] for d in pattern.weekdays)} {pattern.start or '?'}–{pattern.end or '?'}"


def review_meetings(ui: Terminal) -> None:
    course = ui.course()
    pending = ui.store.meeting_proposals(course.id)
    reviewed = [p for p in ui.store.meeting_proposals(course.id, include_reviewed=True) if p not in pending]
    proposals = pending + reviewed
    if not proposals:
        ui.say(
            "No class times found in active syllabi. Import the correct syllabus, paste labeled lecture times, "
            "or add a meeting manually."
        )
        return
    labels = [
        source_label(ui, p) + (" — previously reviewed; review again" if p in reviewed else "") for p in proposals
    ]
    chosen = ui.choose("Class schedule source", [*labels, *(["Discard a class schedule proposal"] if pending else [])])
    if chosen == len(proposals):
        discard_proposal(ui, course, pending, labels[: len(pending)])
        return
    proposal = proposals[chosen]
    explain(ui, proposal, previously_reviewed=proposal in reviewed)
    result = generate_sessions(ui, course, proposal)
    if result is not None:
        new, kept = result
        decide_and_save(ui, course, proposal, new, kept, previously_reviewed=proposal in reviewed)


def source_label(ui: Terminal, proposal: MeetingProposal) -> str:
    source = ui.store.source(proposal.source_id)
    return f"{source.name}, version {source.version}: {'dated sessions' if proposal.dated else 'weekly fallback'}"


def discard_proposal(ui: Terminal, course: Course, pending: list[MeetingProposal], labels: list[str]) -> None:
    unwanted = pending[ui.choose("Choose the proposal to discard", labels)]
    if ui.proceed(
        "Discard this proposal without changing saved classes or Google events",
        "Discard schedule proposal",
        cancel="Keep proposal",
        declined="Schedule proposal kept — nothing was discarded.",
    ):
        ui.store.save_meetings(unwanted, (), ui.store.items(course.id), course)
        ui.say("Discarded the class schedule proposal. Saved classes and Google events were not changed.")


def explain(ui: Terminal, proposal: MeetingProposal, *, previously_reviewed: bool) -> None:
    if previously_reviewed:
        ui.say(
            "This schedule was reviewed or discarded before. Review it again below; "
            "existing class dates will not be duplicated."
        )
    for warning in proposal.warnings:
        ui.say("Check: " + warning)
    for pattern in proposal.patterns:
        evidence = pattern.evidence
        ui.say(f"Class times: {span(pattern)}; page {evidence.page}, OCR {evidence.ocr}\n  {evidence.context}")
    filled = any(s.evidence.inference.startswith("Added from the weekly pattern") for s in proposal.sessions)
    ui.say(
        "Using dated sessions plus the weekly class days the schedule has no row for (see the check above)."
        if filled
        else "Using dated sessions; weekly dates will not be added."
        if proposal.dated
        else "No dated class schedule found; weekly meetings are proposed."
    )
    ui.say(
        "Check office hours were excluded. Holidays are not assumed from a university calendar. "
        "Existing sessions are retained; classes from a removed syllabus can be replaced."
    )


def needs_default_times(proposal: MeetingProposal) -> bool:
    return not proposal.dated or any(s.start is None or s.end is None for s in proposal.sessions)


def parse_exclusions(text: str) -> set[str]:
    return set() if text == "-" else {parse_day_text(t, "Holiday date") for t in text.split(",") if t.strip()}


def range_steps(ui: Terminal, proposal: MeetingProposal) -> list[Step]:
    """Semester start, end (validated against the start inside its own prompt) and extra exclusions."""
    days = sorted(session.day for session in proposal.sessions)

    def start(previous: Any, _: list[Any]) -> date:
        default = previous.isoformat() if previous else (days[0] if days else None)
        return ui.value(
            "Confirm semester start (inclusive YYYY-MM-DD)", lambda text: parse_day(text, "Semester start"), default
        )

    def end(previous: Any, so_far: list[Any]) -> date:
        first = so_far[-1]

        def parse(text: str) -> date:
            value = parse_day(text, "Semester end")
            if value < first:
                raise ValueError(f"Semester end {value} is before the start {first}; enter the last day of classes.")
            if (value - first).days > MAX_SEMESTER_DAYS:
                raise ValueError(
                    f"Semester end {value} is more than {MAX_SEMESTER_DAYS} days after the start "
                    f"{first}; check the year."
                )
            return value

        default = previous.isoformat() if previous else (days[-1] if days else None)
        return ui.value("Confirm semester end (inclusive YYYY-MM-DD)", parse, default)

    def exclusions(previous: Any, _: list[Any]) -> set[str]:
        ui.say("Source exclusions (canceled classes / exam sessions): " + (", ".join(proposal.excluded) or "none"))
        default = ", ".join(sorted(previous)) if previous else None
        return ui.value(
            "Confirm extra holidays/cancellations: comma-separated YYYY-MM-DD, or - for none",
            parse_exclusions,
            default,
            blank="-",
        )

    return [start, end, exclusions]


def slot_steps(ui: Terminal, proposal: MeetingProposal, pattern: MeetingPattern | None, several: bool) -> list[Step]:
    """Weekdays (weekly schedules only) then the class times; dated rows already carry their weekdays."""
    on = {"included": True}
    first = proposal.sessions[0] if proposal.sessions else None

    def include(previous: Any, _: list[Any]) -> bool | Quiet:
        if not (pattern and not proposal.dated and several):
            on["included"] = True
            return Quiet(True)
        on["included"] = ui.yes(f"Include {pattern.label} {span(pattern)}", previous is not False)
        return on["included"]

    def weekdays(previous: Any, _: list[Any]) -> tuple[int, ...] | Quiet:
        if not on["included"]:
            return Quiet(())
        if proposal.dated:
            days = {date.fromisoformat(s.day).weekday() for s in proposal.sessions}
            return Quiet(pattern.weekdays if pattern else tuple(sorted(days)))
        suggestion = previous or (pattern.weekdays if pattern else ())
        return ui.value(
            "Confirm weekdays (R = Thursday; TR = Tuesday/Thursday)",
            parse_weekdays,
            " ".join(DAY_NAMES[d] for d in suggestion) or None,
        )

    def clock(label: str, found: str | None) -> Step:
        def ask(previous: Any, so_far: list[Any]) -> str | None | Quiet:
            if not on["included"]:
                return Quiet(None)
            if not needs_default_times(proposal):
                return Quiet(found)
            opening = so_far[-1] if label == "end" else None

            def parse(text: str) -> str:
                value = parse_clock(text, f"Class {label}")
                if opening and value <= opening:
                    raise ValueError(f"Class end {value} must be later than the class start {opening} on the same day.")
                return value

            return ui.value(f"Confirm class {label} HH:MM", parse, previous or found)

        return ask

    return [
        include,
        weekdays,
        clock("start", (pattern.start if pattern else None) or (first.start if first else None)),
        clock("end", (pattern.end if pattern else None) or (first.end if first else None)),
    ]


def choose_default_pattern(ui: Terminal, proposal: MeetingProposal) -> list[MeetingPattern | None]:
    selected: list[MeetingPattern | None] = list(proposal.patterns)
    if proposal.dated and len(selected) > 1:
        choice = ui.choose(
            "Choose the default class time for dated rows without their own time",
            [f"{p.label}: {span(p)}" for p in proposal.patterns],
        )
        return [proposal.patterns[choice]]
    return selected or [None]


def reminder_step(ui: Terminal) -> Step:
    def ask(previous: Any, _: list[Any]) -> int:
        return ui.number(
            "Class reminder minutes (-1 off)", -1, MAX_REMINDER_MINUTES, str(previous) if previous is not None else "15"
        )

    return ask


def collect_answers(ui: Terminal, proposal: MeetingProposal) -> tuple[date, date, set[str], int, list[Slot]]:
    """Dates and holidays, then each pattern's weekdays and times, then the reminder; Esc steps back one."""
    patterns = choose_default_pattern(ui, proposal)
    steps = range_steps(ui, proposal)
    for pattern in patterns:
        steps += slot_steps(ui, proposal, pattern, len(patterns) > 1)
    steps.append(reminder_step(ui))
    answers = ui.sequence(steps)
    first, last, exclusions, *rest = answers
    slots = []
    for number, pattern in enumerate(patterns):
        included, weekdays, start, end = rest[number * 4 : number * 4 + 4]
        if included and weekdays:
            slots.append(Slot(pattern, weekdays, start or "", end or ""))
    return first, last, exclusions, rest[-1], slots


def generate_sessions(ui: Terminal, course: Course, proposal: MeetingProposal) -> tuple[list[WorkItem], int] | None:
    """The new sessions to save and how many dates already had a class; None when there is nothing to decide."""
    first, last, exclusions, reminder, slots = collect_answers(ui, proposal)
    outside, excluded = dropped_sessions(proposal, first, last, exclusions)
    if outside or excluded:
        ui.say(
            f"Not added: {outside} dated row(s) fall outside {first} to {last} and {excluded} inside it were "
            "excluded (source exclusions and your holidays)."
        )
    generated: list[WorkItem] = []
    for slot in slots:
        expanded = expand_skipping(ui, proposal, course, slot, first, last, exclusions, reminder)
        if expanded is None:
            return None
        generated += expanded
    new = unique_new_sessions(ui, course, generated, ui.store.items(course.id))
    dates = len({(i.day, i.start, i.end) for i in generated})
    if not generated:
        ui.say(
            "No sessions in that range after exclusions. Proposal remains pending; "
            "check the source, dates, and weekdays."
        )
        return None
    if not new:
        ui.say(f"Nothing new to save: all {dates} dates already have classes. Nothing was changed.")
        return None
    show_table(ui, course, new, reminder)
    return new, dates - len(new)


def expand_skipping(
    ui: Terminal,
    proposal: MeetingProposal,
    course: Course,
    slot: Slot,
    first: date,
    last: date,
    exclusions: set[str],
    reminder: int,
) -> list[WorkItem] | None:
    """Expand one pattern. A date whose time cannot exist is named; Enter skips just that date."""
    skipped = set(exclusions)
    while True:
        try:
            return list(
                expand_meetings(
                    proposal, course, slot.weekdays, slot.start, slot.end, first, last, skipped, reminder, slot.pattern
                )
            )
        except MeetingTimeError as problem:
            ui.say(str(problem))
            if not ui.proceed(
                f"Skip {problem.day} and keep the other classes",
                f"Skip {problem.day}",
                cancel="Stop reviewing",
                declined="Class review stopped — nothing was saved. Change the class time or skip that date next time.",
            ):
                return None
            skipped.add(problem.day)
            ui.say(f"Skipping {problem.day}; add that day's class by hand if it should exist.")


def unique_new_sessions(
    ui: Terminal, course: Course, generated: list[WorkItem], existing: list[WorkItem]
) -> list[WorkItem]:
    new: list[WorkItem] = []
    seen: set[tuple[str | None, str | None, str | None]] = set()
    for item in generated:
        key = (item.day, item.start, item.end)
        if key in seen:
            continue
        seen.add(key)
        old = ui.store.meeting_conflicts(item, existing)
        if old:
            ui.say(
                f"RETAIN existing class on {item.day} overlapping {item.start}–{item.end}; the proposed session "
                "was not added. Review saved work for corrections/cancellations."
            )
            for saved in old:
                ui.say("  " + ui.label(saved))
            continue
        new.append(replace(confirm(item, course), revision=1))
    return new


def show_table(ui: Terminal, course: Course, new: list[WorkItem], reminder: int) -> None:
    reminder_label = "off" if reminder == -1 else f"{reminder} minutes before"
    ui.say(f"\n{course.name} | {course.timezone} | {COLORS[course.color]} | Reminder: {reminder_label}")
    ui.say("Date        Start–End    Class / source page (* = OCR)")
    for item in new:
        pages = ", ".join(f"{e.page}{'*' if e.ocr else ''}" for e in item.evidence)
        ui.say(f"{item.day}  {item.start}–{item.end}  {item.title} / p. {pages}")


def decide_and_save(
    ui: Terminal,
    course: Course,
    proposal: MeetingProposal,
    new: list[WorkItem],
    kept: int,
    *,
    previously_reviewed: bool,
) -> None:
    while True:
        answer = ui.class_decision(len(new))
        if answer in {"y", "yes"}:
            ui.store.save_meetings(
                proposal, tuple(new), ui.store.items(course.id), course, previously_reviewed=previously_reviewed
            )
            had = f"; {kept} dates already had classes and were kept" if kept else ""
            ui.say(
                f"Saved {len(new)} class sessions ({len(new)} confirmed locally{had}). "
                f"Nothing was sent; choose {ui.sync_menu} to send them to Google Calendar."
            )
            return
        if answer in {"n", "no"}:
            ui.say(
                "Class sessions not saved — nothing was changed. The schedule proposal is still available to review."
            )
            return
        if answer == "details":
            ui.show_evidence(new)
        else:
            ui.say("Choose yes, no, or details.")
