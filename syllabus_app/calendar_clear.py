"""Reviewed, resumable deletion of app-owned events from one calendar."""

from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Any, Protocol, runtime_checkable

from syllabus_app.domain import check_id, new_id, zone
from syllabus_app.store import StaleState, Store
from syllabus_app.sync import Conflict, Outcome, Provider, ProviderError, RemoteEvent, Target, owned, selected_target


@runtime_checkable
class ClearProvider(Provider, Protocol):
    def app_events(self, target: Target) -> list[RemoteEvent]: ...


@dataclass(frozen=True)
class ClearPreview:
    target: Target
    job: dict[str, Any]
    previous: dict[str, Any] | None
    warnings: tuple[str, ...] = ()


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


def preview_clear(store: Store, provider: ClearProvider, cutoff: date) -> ClearPreview:
    target = selected_target(store, provider)
    previous = store.clear_job(target.key)
    if previous:
        return ClearPreview(Target(**previous["target"]), deepcopy(previous), previous,
                            tuple(previous.get("warnings", [])))
    events, warnings = [], []
    mappings = {m["remote_id"]: (item_id, m) for item_id, key, m in store.mappings() if key == target.key}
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
        events.append({"remote": asdict(remote), "item_id": item_id,
                       "revision": store.item(item_id).revision if mapping else None,
                       "mapping": mapping[1] if mapping else None, "status": "pending", "message": ""})
    events.sort(key=lambda e: (event_day(RemoteEvent(**e["remote"]), target), e["remote"]["id"]))
    job = {"id": new_id(), "target": asdict(target), "cutoff": cutoff.isoformat(), "events": events, "warnings": warnings}
    return ClearPreview(target, job, None, tuple(warnings))


def execute_clear(store: Store, provider: ClearProvider, plan: ClearPreview, *, cancel: bool = False) -> list[Outcome]:
    """Apply only after typed confirmation; cancellation reconciles without deletes."""
    current = selected_target(store, provider)
    if current.key != plan.target.key or (not cancel and current != plan.target):
        raise StaleState("Calendar selection or time zone changed; reopen the clear preview")
    if cancel and plan.previous is None:
        raise ValueError("There is no unfinished clear to cancel")
    job = deepcopy(plan.job)
    with store.clear_transaction(plan.target.key, plan.previous):
        store.save_clear_job(plan.target.key, job, plan.previous)
    results = []
    for index, entry in enumerate(job["events"]):
        if entry["status"] not in {"pending", "retry"}:
            continue
        with store.clear_transaction(plan.target.key, job):
            saved = store.setting("target")
            if not saved or Target(**saved).key != plan.target.key:
                raise StaleState("Calendar selection changed; select the original target to resume or cancel")
            expected = RemoteEvent(**entry["remote"])
            try:
                remote = provider.get(current, expected.id)
                if remote is not None and cancel:
                    status, message = "cancelled", "Remaining deletion cancelled; event retained"
                else:
                    if remote is not None:
                        if remote.id != expected.id or not owned(remote, entry["item_id"]):
                            raise Conflict("Ownership or protected event settings changed")
                        if remote.version != expected.version:
                            raise Conflict("Event changed after preview; review it in a new clear")
                        if event_day(remote, plan.target) > date.fromisoformat(job["cutoff"]):
                            raise Conflict("Event moved beyond the cutoff")
                        provider.delete(current, remote.id, remote.version)
                        if provider.get(current, remote.id) is not None:
                            raise ProviderError("Deletion was not verified; retry this saved clear")
                    status, message = "deleted", "Verified absent from the calendar"
            except Conflict as error:
                status, message = "skipped", str(error)
            except (ProviderError, TimeoutError, ConnectionError) as error:
                status, message = "retry", str(error)
            updated = deepcopy(job)
            updated["events"][index].update(status=status, message=message)
            store.save_clear_job(plan.target.key, updated, job)
        job = updated
        results.append(Outcome(entry["item_id"], expected.payload.get("summary", expected.id), status, message))
    return results
