"""Review-state rules shared by the plain and interactive interfaces.

Both interfaces call these functions so the same action always ends in the same state:

* A dated form or prompt sequence is "Save and confirm": the work is confirmed locally in one
  action. An undated one is saved as a draft that needs a date.
* Mark done / not done and organization edits (important, tags, reminder) keep the review state:
  a draft stays a draft (never silently confirmed) and confirmed work stays confirmed.
"""

from collections.abc import Iterable
from dataclasses import replace

from syllabus_app.application import confirm_item
from syllabus_app.domain import Course, WorkItem, eligible, revise
from syllabus_app.store import Store


def saved_form(store: Store, template: WorkItem, course: Course, **changes) -> WorkItem:
    """The result of saving a work form: dated work is confirmed, undated work is a draft."""
    day = changes.get("day", template.day)
    state = {"date_status": "needs_review" if day else "needs_date", "review_status": "draft"}
    changed = replace(template, **{**changes, **state})
    if day:
        return confirm_item(store, changed, course)
    return replace(changed, revision=changed.revision + 1)


def keep_state(store: Store, item: WorkItem, course: Course, **changes) -> WorkItem:
    """Change completion/organization without changing whether the work was reviewed."""
    if item.review_status == "removed":
        raise ValueError("Restore removed work before changing it")
    if item.review_status == "confirmed" and item.day:
        return confirm_item(store, replace(item, **changes, review_status="draft"), course)
    return revise(item, **changes, review_status=item.review_status)


def toggled_done(store: Store, item: WorkItem, course: Course) -> WorkItem:
    return keep_state(store, item, course, done=not item.done)


def duplicate_of(
    items: list[WorkItem], title: str, day: str | None, start: str | None, *, ignore: str | None = None
) -> WorkItem | None:
    """Saved work with the same title, date and start time (never undated work)."""
    if not day:
        return None
    wanted = title.casefold().strip()
    return next(
        (
            i
            for i in items
            if i.id != ignore
            and i.review_status != "removed"
            and i.day == day
            and (i.start or None) == (start or None)
            and i.title.casefold().strip() == wanted
        ),
        None,
    )


def synced_anywhere(store: Store, item: WorkItem) -> bool:
    """True when a Google event may exist for this work (sent, or an uncertain write is pending)."""
    return any(
        item_id == item.id and not mapping.get("deleted") and (mapping.get("last_revision") or mapping.get("pending"))
        for item_id, _, mapping in store.mappings()
    )


def with_events(store: Store, items: Iterable[WorkItem], target_key: str | None = None) -> list[WorkItem]:
    """The items that have a Google event (on one calendar when `target_key` is given, else on any)."""
    live = {
        item_id
        for item_id, key, mapping in store.mappings()
        if (target_key is None or key == target_key)
        and not mapping.get("deleted")
        and (mapping.get("last_revision") or mapping.get("pending"))
    }
    return [item for item in items if item.id in live]


def saved_note(store: Store, item: WorkItem) -> str:
    """One accurate sentence about what Sync will do with work that was just saved."""
    if item.review_status == "removed":
        return (
            "Sync changes will propose deleting its Google event."
            if synced_anywhere(store, item)
            else "It was never sent to Google, so Sync has nothing to delete."
        )
    if not item.day:
        return "It needs a date and confirmation before Sync can send it."
    if not eligible(item):
        return "It is a draft: confirm it before Sync can send it."
    if synced_anywhere(store, item):
        return "Sync changes will send the update to Google."
    return "Sync changes will create it on the calendar."
