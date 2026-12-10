"""Reviewed, resumable deletion of app-owned events from one calendar."""

from collections.abc import Callable
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import date, datetime
import time
from typing import Any, Protocol, runtime_checkable

from syllabus_app import logs
from syllabus_app.domain import check_id, new_id, zone
from syllabus_app.store import StaleState, Store
from syllabus_app.sync import (
    MAX_CONSECUTIVE_THROTTLES,
    Conflict,
    NotFound,
    Outcome,
    Provider,
    ProviderError,
    RemoteEvent,
    Target,
    Throttled,
    owned,
    selected_target,
)

# An in-flight deletion belongs to one process for this long; a crashed run is resumable afterwards.
LEASE_SECONDS = 120


@runtime_checkable
class ClearProvider(Provider, Protocol):
    def app_events(self, target: Target) -> list[RemoteEvent]: ...


@dataclass(frozen=True)
class ClearPreview:
    target: Target
    job: dict[str, Any]
    previous: dict[str, Any] | None
    warnings: tuple[str, ...] = ()
    # App-marked events this workspace has no mapping for (copies, other workspaces, older workspaces).
    # They are never selected by default; pass their IDs as `include` to preview_clear to select them.
    orphans: tuple[dict[str, str], ...] = ()
    # Why Sync/Clear cannot start yet (shown before any confirmation is requested).
    blocker: str | None = None


def event_day(event: RemoteEvent, target: Target) -> date:
    """The cutoff uses the event's start date in the selected calendar's zone."""
    start = event.payload["start"]
    if "date" in start and "dateTime" not in start:
        return date.fromisoformat(start["date"])
    if "dateTime" in start and "date" not in start:
        instant = datetime.fromisoformat(start["dateTime"])
        if instant.tzinfo is not None:
            return instant.astimezone(zone(target.timezone or "UTC")).date()
    raise ValueError("Event has no unambiguous start date")


def _orphan_reason(store: Store, remote: RemoteEvent, item_id: str) -> str:
    workspace = store.setting("workspace_id")
    marker = remote.payload.get("extendedProperties", {}).get("private", {}).get("workspace")
    if marker and workspace and marker != workspace:
        return "made by a different workspace (another computer or account)"
    try:
        store.item(item_id)
    except ValueError:
        return "not recorded by this workspace (an older or different workspace)"
    return "a copy of a synced event (different Google event ID; moved or duplicated in Google)"


def _resume_preview(store: Store, target: Target, previous: dict[str, Any], clock: Callable[[], float]) -> ClearPreview:
    saved = Target(**previous["target"])
    job, warnings = deepcopy(previous), list(previous.get("warnings", []))
    for entry in job["events"]:
        if entry["status"] != "deleting":
            continue
        if entry.get("lease_until", 0) > clock():
            warnings.append(
                f"Another run is deleting {entry['remote']['payload'].get('summary', entry['remote']['id'])}; "
                "wait for it to finish, then reopen this clear."
            )
        else:
            entry.update(status="retry", message="Interrupted earlier; the event will be checked again", lease_until=0)
    plan_target = saved
    if target.key == saved.key:
        if target.timezone != saved.timezone:
            warnings.append(
                "The calendar's time zone changed since this clear was previewed. Cancel the remaining "
                "deletions, then preview the clear again."
            )
        elif target != saved:  # a rename does not change which events are meant
            plan_target = target
            job["target"] = asdict(target)
    return ClearPreview(plan_target, job, previous, tuple(warnings))


def preview_clear(
    store: Store,
    provider: ClearProvider,
    cutoff: date,
    include: frozenset[str] = frozenset(),
    *,
    clock: Callable[[], float] = time.time,
) -> ClearPreview:
    target = selected_target(store, provider)
    previous = store.clear_job(target.key)
    if previous:
        return _resume_preview(store, target, previous, clock)
    events, warnings, orphans = [], [], []
    mappings = {m["remote_id"]: (item_id, m) for item_id, key, m in store.mappings() if key == target.key}
    blocked = any(m.get("pending") for _, m in mappings.values())
    blocker = "Resolve pending Sync operations (run Sync) before clearing this calendar." if blocked else None
    for remote in provider.app_events(target):
        markers = remote.payload.get("extendedProperties", {}).get("private", {})
        if markers.get("app") != "syllabus-calendar":
            continue
        title = remote.payload.get("summary", remote.id)
        try:
            item_id = markers["item"]
            check_id(item_id)
            day = event_day(remote, target)
            if day > cutoff:
                continue
            if not owned(remote, item_id):
                raise ValueError("guests, recurrence or other protected event settings")
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            warnings.append(f"Skipped {title}: {error}")
            continue
        mapping = mappings.get(remote.id)
        if mapping and mapping[0] != item_id:
            warnings.append(f"Skipped {title}: local and remote ownership differ")
            continue
        if mapping is None and remote.id not in include:
            orphans.append(
                {
                    "id": remote.id,
                    "title": title,
                    "day": day.isoformat(),
                    "reason": _orphan_reason(store, remote, item_id),
                }
            )
            continue
        events.append(
            {
                "remote": asdict(remote),
                "item_id": item_id,
                "revision": store.item(item_id).revision if mapping else None,
                "mapping": mapping[1] if mapping else None,
                "status": "pending",
                "message": "",
                "group": "mapped" if mapping else "unrecorded",
            }
        )
    events.sort(key=lambda e: (event_day(RemoteEvent(**e["remote"]), target), e["remote"]["id"]))
    job = {
        "id": new_id(),
        "target": asdict(target),
        "cutoff": cutoff.isoformat(),
        "events": events,
        "warnings": warnings,
    }
    return ClearPreview(target, job, None, tuple(warnings), tuple(orphans), blocker)


def _delete_event(
    provider: ClearProvider,
    current: Target,
    plan: ClearPreview,
    job: dict[str, Any],
    entry: dict[str, Any],
    cancel: bool,
) -> tuple[str, str, bool]:
    """All provider I/O for one event: (status, message, throttled). No database transaction is open."""
    expected = RemoteEvent(**entry["remote"])
    try:
        remote = provider.get(current, expected.id)
        if remote is not None and cancel:
            return "cancelled", "Remaining deletion cancelled; event retained", False
        if remote is None:
            return "deleted", "Already absent: Google reports this event deleted", False
        if remote.id != expected.id or not owned(remote, entry["item_id"]):
            raise Conflict("Ownership or protected event settings changed")
        if remote.version != expected.version:
            raise Conflict("Event changed after preview; review it in a new clear")
        if event_day(remote, plan.target) > date.fromisoformat(job["cutoff"]):
            raise Conflict("Event moved beyond the cutoff")
        provider.delete(current, remote.id, remote.version)
        if provider.get(current, remote.id) is not None:
            raise ProviderError("Deletion was not verified; retry this saved clear")
        return "deleted", "Deleted; Google confirms it is gone", False
    except Conflict as error:
        return "skipped", str(error), False
    except NotFound:
        return (
            "retry",
            (
                "Google answered 'not found' (HTTP 404), which does not prove the event is gone. "
                "Nothing was recorded as deleted; run the clear again."
            ),
            False,
        )
    except Throttled as error:
        return "retry", str(error), True
    except (ProviderError, TimeoutError, ConnectionError) as error:
        return "retry", str(error), False


def _checked_target(store: Store, provider: ClearProvider, plan: ClearPreview, cancel: bool) -> Target:
    """The calendar selected right now, provided it is still the one the preview was made for."""
    current = selected_target(store, provider)
    if current.key != plan.target.key:
        raise StaleState("Calendar selection changed; reopen the clear preview")
    if not cancel and current != plan.target:
        raise StaleState(
            "The calendar's time zone changed since this clear was previewed. Cancel the remaining "
            "deletions, then preview the clear again."
            if current.timezone != plan.target.timezone
            else "Calendar selection changed; reopen the clear preview"
        )
    if cancel and plan.previous is None:
        raise ValueError("There is no unfinished clear to cancel")
    return current


def _release_lease(store: Store, key: str, job: dict[str, Any], index: int) -> None:
    """Interrupted (Ctrl+C): free the event's lease so the clear can resume at once."""
    released = deepcopy(job)
    released["events"][index].update(status="retry", message="Interrupted; will be checked again", lease_until=0)
    try:
        store.advance_clear_job(key, released, job)
    except StaleState:
        pass


def execute_clear(
    store: Store,
    provider: ClearProvider,
    plan: ClearPreview,
    *,
    cancel: bool = False,
    clock: Callable[[], float] = time.time,
) -> list[Outcome]:
    """Apply only after typed confirmation; cancellation reconciles without deletes.

    Each event is journaled (intent), handled with no database transaction open,
    and journaled again (result), so a slow request never blocks other processes.
    """
    current = _checked_target(store, provider, plan, cancel)
    key = plan.target.key
    job = deepcopy(plan.job)
    store.advance_clear_job(key, job, plan.previous)
    results, throttled = [], 0
    for index, entry in enumerate(job["events"]):
        if entry["status"] not in {"pending", "retry"}:
            continue
        title = entry["remote"]["payload"].get("summary", entry["remote"]["id"])
        if throttled >= MAX_CONSECUTIVE_THROTTLES:
            results.append(
                Outcome(
                    entry["item_id"],
                    title,
                    "retry",
                    "Not attempted: Google is limiting requests. Wait a few minutes, then run the clear again.",
                )
            )
            continue
        saved = store.setting("target")
        if not saved or Target(**saved).key != key:
            raise StaleState("Calendar selection changed; select the original target to resume or cancel")
        intent = deepcopy(job)
        intent["events"][index].update(
            status="deleting", message="Deletion requested", lease_until=clock() + LEASE_SECONDS
        )
        store.advance_clear_job(key, intent, job)
        job = intent
        try:
            status, message, limited = _delete_event(provider, current, plan, job, entry, cancel)
        except BaseException:
            _release_lease(store, key, job, index)
            raise
        throttled = throttled + 1 if limited else 0
        updated = deepcopy(job)
        updated["events"][index].update(status=status, message=message, lease_until=0)
        store.advance_clear_job(key, updated, job)
        job = updated
        logs.record("clear_event", item=entry["item_id"], status=status)
        results.append(Outcome(entry["item_id"], title, status, message))
    return results
