"""Explicit preview and durable, resumable outbound operations behind a provider."""

from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
import json
from typing import Any, Protocol

from syllabus_app.domain import WorkItem, eligible, event_payload, new_id
from syllabus_app.store import StaleState, Store


class ProviderError(Exception):
    """Recoverable transport/access failure. Adapters must not include secrets."""


class Conflict(ProviderError):
    """Remote identity or version needs deliberate user review."""


@dataclass(frozen=True)
class Target:
    service: str
    account: str
    calendar_id: str
    name: str
    writable: bool = True
    timezone: str | None = None

    @property
    def key(self) -> str:
        # Service namespace prevents simulated mappings being used by Google.
        return json.dumps([self.service, self.account, self.calendar_id])


@dataclass(frozen=True)
class RemoteEvent:
    id: str
    version: str
    payload: dict[str, Any]
    link: str = ""
    modifiable: bool = True


class Provider(Protocol):
    def calendars(self) -> list[Target]: ...
    def resolve(self, calendar_id: str) -> Target: ...
    def get(self, target: Target, event_id: str) -> RemoteEvent | None: ...
    def create(self, target: Target, event_id: str, payload: dict[str, Any]) -> RemoteEvent: ...
    def update(self, target: Target, event_id: str, payload: dict[str, Any], version: str) -> RemoteEvent: ...
    def delete(self, target: Target, event_id: str, version: str) -> None: ...


@dataclass(frozen=True)
class Operation:
    item_id: str
    title: str
    revision: int
    kind: str
    payload: dict[str, Any] | None
    before: dict[str, Any] | None


@dataclass(frozen=True)
class Preview:
    target: Target
    operations: tuple[Operation, ...]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class Outcome:
    item_id: str
    title: str
    status: str
    message: str
    link: str = ""


def same_payload(left: dict[str, Any] | None, right: dict[str, Any] | None) -> bool:
    """Compare controlled fields, accepting Google's equivalent UTC spellings."""
    def normalized(payload: dict[str, Any] | None) -> Any:
        if payload is None:
            return None
        result = deepcopy(payload)
        for name in ("start", "end"):
            value = result.get(name, {})
            if "dateTime" in value:
                try:
                    instant = datetime.fromisoformat(value["dateTime"])
                    if instant.tzinfo is not None:
                        value["dateTime"] = instant.astimezone(UTC).isoformat()
                        # Single events can return a canonical zone alias. The
                        # explicit UTC instant determines their actual timing.
                        value.pop("timeZone", None)
                except (ValueError, TypeError):
                    pass
        reminders = result.get("reminders", {})
        if not reminders.get("useDefault", True):
            reminders["overrides"] = sorted(reminders.get("overrides", []), key=lambda r: (r["method"], r["minutes"]))
        return result
    return normalized(left) == normalized(right)


def select_target(store: Store, provider: Provider, calendar_id: str) -> Target:
    target = provider.resolve(calendar_id)
    if not target.writable or target.calendar_id == "primary":
        raise ProviderError("Select a writable calendar with a resolved canonical identity")
    store.set_setting("target", asdict(target))
    return target


def selected_target(store: Store, provider: Provider) -> Target:
    saved = store.setting("target")
    if not saved:
        raise ProviderError("Connect and select a calendar first")
    target = provider.resolve(saved["calendar_id"])
    if target.key != Target(**saved).key:
        raise ProviderError("Connected account changed. Select its calendar explicitly before syncing")
    if not target.writable:
        raise ProviderError("The selected calendar is read-only")
    return target


def preview(store: Store, provider: Provider) -> Preview:
    target = selected_target(store, provider)
    if store.clear_job(target.key):
        raise StaleState("Finish or cancel the pending calendar clear before Sync")
    operations = []
    warnings = []
    for item in store.items():
        mapping = store.mapping(item.id, target.key)
        try:
            payload = event_payload(item, store.course(item.course_id), target.timezone) if eligible(item) else None
        except ValueError as error:
            warnings.append(f"{item.title}: {error}")
            payload = None
        if mapping and mapping.get("pending"):
            kind = "reconcile"
        elif mapping and mapping.get("deleted") and mapping.get("cleared_revision") == item.revision:
            continue
        elif item.review_status == "removed" and mapping and not mapping.get("deleted"):
            kind = "delete"
        elif payload is not None and (not mapping or mapping.get("deleted")):
            kind = "create"
        elif payload is not None and mapping and not same_payload(payload, mapping.get("last_payload")):
            kind = "update"
        else:
            continue
        operations.append(Operation(item.id, item.title, item.revision, kind, payload, mapping))
    return Preview(target, tuple(operations), tuple(warnings))


def owned(remote: RemoteEvent, item_id: str) -> bool:
    markers = remote.payload.get("extendedProperties", {}).get("private", {})
    return remote.modifiable and markers.get("app") == "syllabus-calendar" and markers.get("item") == item_id


def _prepare(store: Store, target: Target, op: Operation) -> dict[str, Any]:
    mapping: dict[str, Any] = deepcopy(op.before) if op.before else {
        "remote_id": new_id(), "version": None, "last_payload": None,
        "last_revision": 0, "deleted": False, "pending": None, "outcome": "never sent",
    }
    if op.kind != "reconcile":
        if op.kind == "create" and mapping.get("deleted") and (mapping["last_revision"] or mapping.get("recreate")):
            # A deliberately recreated event needs a fresh Google ID; deleted
            # IDs may remain reserved. Uncertain writes retain their saved ID.
            mapping["remote_id"] = new_id()
            mapping.pop("recreate", None)
        mapping["pending"] = {
            "kind": op.kind, "payload": op.payload, "revision": op.revision,
            "expected_version": mapping["version"], "operation_id": new_id(),
            "calendar_timezone": target.timezone,
        }
    mapping["outcome"] = "pending"
    # Commit the remote ID and operation before any provider write.
    store.save_mapping(op.item_id, target.key, mapping, op.before, op.revision)
    return mapping


def _run_pending(store: Store, provider: Provider, target: Target, item: WorkItem, mapping: dict[str, Any]) -> dict[str, Any]:
    pending = mapping["pending"]
    if not pending:
        raise StaleState("No operation remains to reconcile")
    remote = provider.get(target, mapping["remote_id"])
    kind, payload = pending["kind"], pending["payload"]
    if remote and (remote.id != mapping["remote_id"] or not owned(remote, item.id)):
        raise Conflict("Ownership changed; this event will not be modified")
    already_applied = (kind == "delete" and remote is None) or (
        kind != "delete" and remote is not None and same_payload(remote.payload, payload)
    )
    if not already_applied:
        if (kind != "delete" and payload and "date" in payload.get("start", {})
                and pending.get("calendar_timezone", target.timezone) != target.timezone):
            raise Conflict("The calendar time zone changed. Review the remote state and preview the all-day reminder again.")
        current = store.item(item.id)
        if current.revision != pending["revision"]:
            # A changed local revision cannot authorize a previously unperformed
            # operation. An uncertain write that did land is reconciled above.
            if kind == "create" and remote is not None:
                raise Conflict("Pending create differs remotely; review it before continuing")
            if kind != "create" and (remote is None or remote.version != pending["expected_version"]):
                raise Conflict("Pending operation and remote state differ; review the conflict")
            mapping = deepcopy(mapping)
            mapping["pending"] = None
            mapping["deleted"] = kind == "create" and mapping["last_payload"] is None
            mapping["outcome"] = "cancelled stale operation; review latest revision"
            return mapping
        if kind == "create":
            if remote is not None:
                raise Conflict("An event already uses this identity with different content")
            remote = provider.create(target, mapping["remote_id"], payload)
        else:
            if remote is None:
                raise Conflict("The remote event was deleted; review before recreating it")
            if remote.version != pending["expected_version"]:
                raise Conflict("The event was edited outside this app; review the remote change")
            if kind == "update":
                remote = provider.update(target, remote.id, payload, remote.version)
            else:
                provider.delete(target, remote.id, remote.version)
                remote = None
    if remote and (not owned(remote, item.id) or remote.id != mapping["remote_id"] or not same_payload(remote.payload, payload)):
        raise Conflict("Provider returned an unexpected event; inspect before retrying")
    result = deepcopy(mapping)
    result.update(
        version=remote.version if remote else None, last_payload=payload if kind != "delete" else None,
        last_revision=pending["revision"], deleted=kind == "delete", pending=None, outcome="sent",
        link=remote.link if remote else "",
    )
    return result


def execute(store: Store, provider: Provider, plan: Preview) -> list[Outcome]:
    """Called only after the UI/user accepts this exact target and operation list."""
    if selected_target(store, provider) != plan.target:
        raise StaleState("Calendar selection changed; preview again")
    outcomes = []
    for op in plan.operations:
        mapping = None
        try:
            mapping = _prepare(store, plan.target, op)
            completed = _run_pending(store, provider, plan.target, store.item(op.item_id), mapping)
            store.save_mapping(op.item_id, plan.target.key, completed, mapping)
            outcomes.append(Outcome(op.item_id, op.title, "success", completed["outcome"], completed.get("link", "")))
        except (ProviderError, TimeoutError, ConnectionError, StaleState) as error:
            status = "conflict" if isinstance(error, Conflict) else "retry"
            # Do not overwrite another process's state when compare-and-swap fails.
            if mapping is not None:
                failed = deepcopy(mapping)
                failed["outcome"] = status + ": " + str(error)
                try:
                    store.save_mapping(op.item_id, plan.target.key, failed, mapping)
                except StaleState:
                    pass
            outcomes.append(Outcome(op.item_id, op.title, status, str(error)))
    return outcomes


def inspect_conflict(store: Store, provider: Provider, item_id: str) -> RemoteEvent | None:
    target = selected_target(store, provider)
    mapping = store.mapping(item_id, target.key)
    if not mapping:
        raise ValueError("No mapped event for this target")
    return provider.get(target, mapping["remote_id"])


def accept_remote_version(store: Store, provider: Provider, item_id: str, expected: RemoteEvent | None) -> None:
    """Explicit permission to use a reviewed remote version in the NEXT preview.

    A missing event becomes a proposed recreation with a fresh remote ID. No
    provider mutation occurs here; a separately confirmed Sync is still needed.
    """
    target = selected_target(store, provider)
    mapping = store.mapping(item_id, target.key)
    if not mapping:
        raise ValueError("No mapped event for this target")
    remote = provider.get(target, mapping["remote_id"])
    if remote != expected:
        raise Conflict("Remote event changed again; inspect it again")
    if remote is not None and not owned(remote, item_id):
        raise Conflict("This app no longer owns that event; overwrite is forbidden")
    result = deepcopy(mapping)
    result.pop("cleared_revision", None)
    result.update(version=remote.version if remote else None, pending=None,
                  last_payload=remote.payload if remote else None, deleted=remote is None,
                  recreate=remote is None,
                  outcome="remote version reviewed; preview local changes again")
    store.save_mapping(item_id, target.key, result, mapping)
