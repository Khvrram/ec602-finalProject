"""Explicit preview and durable, resumable outbound operations behind a provider."""

from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
import json
import re
from typing import Any, Protocol

from syllabus_app import logs
from syllabus_app.domain import WorkItem, eligible, event_payload, new_id
from syllabus_app.store import BUSY, StaleState, Store, StoreBusy


class ProviderError(Exception):
    """Recoverable transport/access failure. Adapters must not include secrets."""


class Conflict(ProviderError):
    """Remote identity or version needs deliberate user review."""


class NotFound(ProviderError):
    """The service has no such event ID in this calendar (HTTP 404): it never existed.

    A deleted event is different: it is reported as absent (`get` returns None).
    """


class Throttled(ProviderError):
    """The service rate-limited the request before processing it."""

    retry_after: float | None = None


# After this many throttled operations in a row, stop and leave the rest untouched.
MAX_CONSECUTIVE_THROTTLES = 3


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


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Fields this app adds or that Google may not echo; they never decide whether text changed.
_IGNORED_TOP = ("visibility", "transparency")
_IGNORED_MARKERS = ("workspace",)


def cosmetic_text(value: Any) -> Any:
    """Line endings, control characters and edge whitespace do not make two texts different."""
    if not isinstance(value, str):
        return value
    value = _CONTROL.sub("", value.replace("\r\n", "\n").replace("\r", "\n"))
    return "\n".join(line.rstrip() for line in value.split("\n")).strip()


def same_payload(left: dict[str, Any] | None, right: dict[str, Any] | None) -> bool:
    """Compare controlled fields, accepting Google's equivalent UTC spellings and cosmetic text cleanup."""

    def normalized(payload: dict[str, Any] | None) -> Any:
        if payload is None:
            return None
        result = deepcopy(payload)
        for name in _IGNORED_TOP:
            result.pop(name, None)
        for name in ("summary", "description", "location"):
            if name in result:
                result[name] = cosmetic_text(result[name])
        private = result.get("extendedProperties", {}).get("private", {})
        for name in _IGNORED_MARKERS:
            private.pop(name, None)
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
    if asdict(target) != saved:
        store.set_setting("target", asdict(target))  # Its time zone or name changed since it was selected.
    return target


def workspace_id(store: Store) -> str:
    """Stable random ID of this workspace; stamped on events so copies and other workspaces stand out."""
    saved = store.setting("workspace_id")
    if isinstance(saved, str) and saved:
        return saved
    created = new_id()
    store.set_setting("workspace_id", created)
    return created


def event_defaults(item: WorkItem, workspace: str) -> dict[str, Any]:
    """Fields the app chooses: class sessions and exams block time (Busy); deadlines do not. All are Private."""
    return {"transparency": "opaque" if item.kind in ("meeting", "exam") else "transparent", "workspace": workspace}


def stamped_payload(item: WorkItem, store: Store, target: Target, workspace: str) -> dict[str, Any]:
    payload = event_payload(item, store.course(item.course_id), target.timezone, store.source_names(item))
    defaults = event_defaults(item, workspace)
    payload["transparency"] = defaults["transparency"]
    payload["extendedProperties"]["private"]["workspace"] = workspace
    return payload


def unrecorded_events(store: Store, provider: Provider, target: Target) -> list[RemoteEvent]:
    """App-marked events on the calendar that this workspace has no mapping for."""
    lister = getattr(provider, "app_events", None)
    if lister is None:
        return []
    known = {m.get("remote_id") for _, key, m in store.mappings() if key == target.key}
    return [event for event in lister(target) if event.id not in known]


def unrecorded_warning(store: Store, provider: Provider, target: Target) -> str | None:
    try:
        count = len(unrecorded_events(store, provider, target))
    except ProviderError:
        return None
    if not count:
        return None
    return (
        f"{count} event(s) made by this app already exist on this calendar but are not recorded by this "
        "workspace (another computer or Google account, or an older workspace). Syncing creates new copies; "
        "Clear lists them separately."
    )


def stale_event_message(item: WorkItem, mapping: dict[str, Any] | None) -> str | None:
    """Describe a calendar event whose local work is no longer approved for sending."""
    if (
        not mapping
        or mapping.get("deleted")
        or mapping.get("pending")
        or not mapping.get("version")
        or item.review_status == "removed"
        or eligible(item)
    ):
        return None
    state = "has no date" if not item.day else "is a draft again"
    fix = "add and confirm a date" if not item.day else "confirm it"
    return (
        f"{item.title} is on the calendar but now {state}; {fix} to update the event, "
        "or remove the item to delete the event"
    )


def flagged_conflict(mapping: dict[str, Any] | None) -> str | None:
    """What the last calendar check found wrong with this event, when it left a conflict flag."""
    outcome = str((mapping or {}).get("outcome", ""))
    return (outcome.partition(": ")[2] or outcome) if outcome.startswith("conflict") else None


def preview(store: Store, provider: Provider) -> Preview:
    target = selected_target(store, provider)
    if store.clear_job(target.key):
        raise StaleState("Finish or cancel the pending calendar clear before Sync")
    operations = []
    warnings = []
    workspace = workspace_id(store)
    for item in store.items():
        mapping = store.mapping(item.id, target.key)
        try:
            payload = stamped_payload(item, store, target, workspace) if eligible(item) else None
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
            if detail := flagged_conflict(mapping):
                warnings.append(f"{item.title}: {detail} (use Review remote conflict)")
            elif message := stale_event_message(item, mapping):
                warnings.append(message)
            continue
        if kind in ("update", "delete") and (detail := flagged_conflict(mapping)) and not detail.startswith("deleted"):
            # Sync would refuse it: the event was edited in Google after the last check.
            warnings.append(f"{item.title}: {detail}; this change is not sent until you use Review remote conflict")
            continue
        operations.append(Operation(item.id, item.title, item.revision, kind, payload, mapping))
    if not any(key == target.key for _, key, _ in store.mappings()):
        if note := unrecorded_warning(store, provider, target):
            warnings.append(note)
    return Preview(target, tuple(operations), tuple(warnings))


def cleared_items(store: Store, target: Target) -> list[WorkItem]:
    """Confirmed work whose Google event a calendar Clear deleted. Sync does not send these again on its own."""
    cleared = []
    for item in store.items():
        mapping = store.mapping(item.id, target.key)
        if (
            mapping
            and mapping.get("deleted")
            and not mapping.get("pending")
            and mapping.get("cleared_revision") == item.revision
            and eligible(item)
        ):
            cleared.append(item)
    return cleared


def send_cleared_again(store: Store, target: Target, items: list[WorkItem]) -> int:
    """Allow cleared work back into the next preview (as a CREATE). Nothing is sent here."""
    rearmed = 0
    for item in items:
        mapping = store.mapping(item.id, target.key)
        if not mapping or mapping.get("cleared_revision") != item.revision:
            continue
        again = deepcopy(mapping)
        again.pop("cleared_revision")
        again["outcome"] = "cleared earlier; approved to send again"
        store.save_mapping(item.id, target.key, again, mapping)
        rearmed += 1
    return rearmed


def owned(remote: RemoteEvent, item_id: str) -> bool:
    markers = remote.payload.get("extendedProperties", {}).get("private", {})
    return remote.modifiable and markers.get("app") == "syllabus-calendar" and markers.get("item") == item_id


def _prepare(store: Store, target: Target, op: Operation) -> dict[str, Any]:
    mapping: dict[str, Any] = (
        deepcopy(op.before)
        if op.before
        else {
            "remote_id": new_id(),
            "version": None,
            "last_payload": None,
            "last_revision": 0,
            "deleted": False,
            "pending": None,
            "outcome": "never sent",
        }
    )
    if op.kind != "reconcile":
        if op.kind == "create" and mapping.get("deleted") and (mapping["last_revision"] or mapping.get("recreate")):
            # A deliberately recreated event needs a fresh Google ID; deleted
            # IDs may remain reserved. Uncertain writes retain their saved ID.
            mapping["remote_id"] = new_id()
            mapping.pop("recreate", None)
        mapping["pending"] = {
            "kind": op.kind,
            "payload": op.payload,
            "revision": op.revision,
            "expected_version": mapping["version"],
            "operation_id": new_id(),
            "calendar_timezone": target.timezone,
        }
    mapping["outcome"] = "pending"
    # Commit the remote ID and operation before any provider write.
    store.save_mapping(op.item_id, target.key, mapping, op.before, op.revision)
    return mapping


VERBS = {"create": ("created", "Created"), "update": ("updated", "Updated"), "delete": ("deleted", "Deleted")}


def _fetch(provider: Provider, target: Target, mapping: dict[str, Any], kind: str) -> tuple[RemoteEvent | None, bool]:
    """Read the mapped event. Returns (event or None, never_existed).

    Only a pending create with no earlier remote state may treat HTTP 404 as
    "never created". For an event this app already made, 404 is an unexplained
    answer and must be retried rather than recorded as a deletion.
    """
    try:
        return provider.get(target, mapping["remote_id"]), False
    except NotFound:
        if kind == "create" and mapping.get("version") is None and not mapping.get("last_payload"):
            return None, True
        raise ProviderError(
            "Google could not find an event this app created (HTTP 404). Nothing was changed; run Sync again to retry."
        ) from None


def _cancel_stale(
    mapping: dict[str, Any], pending: dict[str, Any], remote: RemoteEvent | None, never_existed: bool
) -> dict[str, Any]:
    """The local revision moved on: drop the saved operation unless the remote state shows it half-landed."""
    kind = pending["kind"]
    # A changed local revision cannot authorize a previously unperformed operation.
    # An uncertain write that did land is reconciled by the caller.
    if kind == "create" and remote is not None:
        raise Conflict("Pending create differs remotely; review it before continuing")
    if kind != "create" and (remote is None or remote.version != pending["expected_version"]):
        raise Conflict("Pending operation and remote state differ; review the conflict")
    cancelled = deepcopy(mapping)
    cancelled["pending"] = None
    cancelled["deleted"] = kind == "create" and cancelled["last_payload"] is None
    if kind == "create" and remote is None and not never_existed:
        # The event existed and is gone; Google keeps deleted IDs reserved.
        cancelled["recreate"] = True
    cancelled["outcome"] = "cancelled stale operation; review latest revision"
    return cancelled


def _perform(
    provider: Provider, target: Target, mapping: dict[str, Any], pending: dict[str, Any], remote: RemoteEvent | None
) -> RemoteEvent | None:
    """Send the saved operation to Google after checking the remote event is still what it was."""
    kind, payload = pending["kind"], pending["payload"]
    if kind == "create":
        if remote is not None:
            raise Conflict("An event already uses this identity with different content")
        return provider.create(target, mapping["remote_id"], payload)
    if remote is None:
        raise Conflict("The remote event was deleted; review before recreating it")
    if remote.version != pending["expected_version"] and not same_payload(remote.payload, mapping["last_payload"]):
        # A new version with every field this app manages unchanged (a reverted edit, a location added in
        # Google) is safe: the request below sends only managed fields, guarded by the version just read.
        raise Conflict("The event was edited outside this app; review the remote change")
    if kind == "update":
        return provider.update(target, remote.id, payload, remote.version)
    provider.delete(target, remote.id, remote.version)
    return None


def _run_pending(
    store: Store, provider: Provider, target: Target, item: WorkItem, mapping: dict[str, Any]
) -> tuple[dict[str, Any], str]:
    """Perform or reconcile the saved operation. Returns (mapping, "sent" | "confirmed" | "cancelled")."""
    pending = mapping["pending"]
    if not pending:
        raise StaleState("No operation remains to reconcile")
    kind, payload = pending["kind"], pending["payload"]
    remote, never_existed = _fetch(provider, target, mapping, kind)
    if remote and (remote.id != mapping["remote_id"] or not owned(remote, item.id)):
        raise Conflict("Ownership changed; this event will not be modified")
    already_applied = (kind == "delete" and remote is None) or (
        kind != "delete" and remote is not None and same_payload(remote.payload, payload)
    )
    how = "confirmed"
    if not already_applied:
        how = "sent"
        if (
            kind != "delete"
            and payload
            and "date" in payload.get("start", {})
            and pending.get("calendar_timezone", target.timezone) != target.timezone
        ):
            raise Conflict(
                "The calendar time zone changed. Review the remote state and preview the all-day reminder again."
            )
        if store.item(item.id).revision != pending["revision"]:
            return _cancel_stale(mapping, pending, remote, never_existed), "cancelled"
        remote = _perform(provider, target, mapping, pending, remote)
    if remote and (
        not owned(remote, item.id) or remote.id != mapping["remote_id"] or not same_payload(remote.payload, payload)
    ):
        raise Conflict("Provider returned an unexpected event; inspect before retrying")
    result = deepcopy(mapping)
    result.update(
        version=remote.version if remote else None,
        last_payload=payload if kind != "delete" else None,
        last_revision=pending["revision"],
        deleted=kind == "delete",
        pending=None,
        outcome=VERBS[kind][0] if how == "sent" else f"{VERBS[kind][0]} (confirmed after an interrupted attempt)",
        link=remote.link if remote else "",
    )
    result.pop("recreate", None)
    return result, how


def _outcome(store: Store, op: Operation, before: dict[str, Any], completed: dict[str, Any], how: str) -> Outcome:
    pending = before["pending"]
    kind = pending["kind"]
    if how == "cancelled":
        return Outcome(
            op.item_id,
            op.title,
            "cancelled",
            "Nothing was sent: this saved operation was out of date. Run Sync again to review the latest version.",
        )
    if how == "confirmed" and store.item(op.item_id).revision != pending["revision"]:
        return Outcome(
            op.item_id,
            op.title,
            "reconciled",
            f"The earlier change ({VERBS[kind][0]}) was already in Google and is now recorded. Newer local "
            "changes were not sent; run Sync again.",
            completed.get("link", ""),
        )
    if kind == "delete" and how == "confirmed":
        return Outcome(op.item_id, op.title, "success", "Already gone from Google; nothing was left to delete.")
    note = "" if how == "sent" else " (it was already in Google after an interrupted attempt)"
    return Outcome(
        op.item_id, op.title, "success", VERBS[kind][1] + " in Google" + note + ".", completed.get("link", "")
    )


def execute(store: Store, provider: Provider, plan: Preview) -> list[Outcome]:
    """Called only after the UI/user accepts this exact target and operation list."""
    if selected_target(store, provider) != plan.target:
        raise StaleState("Calendar selection changed; preview again")
    outcomes = []
    throttled = 0
    for index, op in enumerate(plan.operations):
        if throttled >= MAX_CONSECUTIVE_THROTTLES:
            outcomes.append(
                Outcome(
                    op.item_id,
                    op.title,
                    "retry",
                    "Not attempted: Google is limiting requests. Wait a few minutes, then run Sync again.",
                )
            )
            continue
        mapping = None
        try:
            mapping = _prepare(store, plan.target, op)
            completed, how = _run_pending(store, provider, plan.target, store.item(op.item_id), mapping)
            store.save_mapping(op.item_id, plan.target.key, completed, mapping)
            outcomes.append(_outcome(store, op, mapping, completed, how))
            throttled = 0
            logs.record("sync_operation", item=op.item_id, kind=mapping["pending"]["kind"], status=outcomes[-1].status)
        except (ProviderError, TimeoutError, ConnectionError, StaleState) as error:
            status = "conflict" if isinstance(error, Conflict) else "retry"
            throttled = throttled + 1 if isinstance(error, Throttled) else 0
            logs.record("sync_operation_failed", error, item=op.item_id, kind=op.kind, status=status)
            # Do not overwrite another process's state when compare-and-swap fails.
            if mapping is not None:
                failed = deepcopy(mapping)
                failed["outcome"] = status + ": " + str(error)
                try:
                    store.save_mapping(op.item_id, plan.target.key, failed, mapping)
                except (StaleState, StoreBusy):
                    pass
            outcomes.append(Outcome(op.item_id, op.title, status, str(error)))
        except StoreBusy as error:
            logs.record("sync_busy", error, item=op.item_id)
            outcomes += _busy_outcomes(plan.operations[index:], outcomes, may_have_landed=mapping is not None)
            break
    return outcomes


def _busy_outcomes(rest: tuple[Operation, ...], done: list[Outcome], may_have_landed: bool) -> list[Outcome]:
    """Another window took the database mid-run: say what was sent and what was not, and stop."""
    sent = sum(o.status in ("success", "reconciled") for o in done)
    plural = " was" if sent == 1 else "s were"
    if sent and may_have_landed:
        ahead = f"{sent} change{plural} already sent, and 1 more may already be in Google"
    elif sent:
        ahead = f"{sent} change{plural} already sent"
    elif may_have_landed:
        ahead = "1 change may already be in Google"
    else:
        ahead = "Nothing was sent"
    tail = f"{ahead}; run Sync again to finish."
    started = (
        "The record of this change could not be saved, so it may already be in Google."
        if may_have_landed
        else "This change was not sent."
    )
    first, others = rest[0], rest[1:]
    return [
        Outcome(first.item_id, first.title, "retry", f"{BUSY} {started} {tail}"),
        *(Outcome(o.item_id, o.title, "retry", f"Not attempted: another window was saving. {tail}") for o in others),
    ]


def inspect_conflict(store: Store, provider: Provider, item_id: str) -> RemoteEvent | None:
    target = selected_target(store, provider)
    mapping = store.mapping(item_id, target.key)
    if not mapping:
        raise ValueError("No mapped event for this target")
    return _fetch(provider, target, mapping, (mapping.get("pending") or {}).get("kind", ""))[0]


def accept_remote_version(store: Store, provider: Provider, item_id: str, expected: RemoteEvent | None) -> None:
    """Explicit permission to use a reviewed remote version in the NEXT preview.

    A missing event becomes a proposed recreation with a fresh remote ID. No
    provider mutation occurs here; a separately confirmed Sync is still needed.
    """
    target = selected_target(store, provider)
    mapping = store.mapping(item_id, target.key)
    if not mapping:
        raise ValueError("No mapped event for this target")
    remote = _fetch(provider, target, mapping, (mapping.get("pending") or {}).get("kind", ""))[0]
    if remote != expected:
        raise Conflict("Remote event changed again; inspect it again")
    if remote is not None and not owned(remote, item_id):
        raise Conflict("This app no longer owns that event; overwrite is forbidden")
    result = deepcopy(mapping)
    result.pop("cleared_revision", None)
    result.update(
        version=remote.version if remote else None,
        pending=None,
        last_payload=remote.payload if remote else None,
        deleted=remote is None,
        recreate=remote is None,
        outcome="remote version reviewed; preview local changes again",
    )
    store.save_mapping(item_id, target.key, result, mapping)


@dataclass(frozen=True)
class Finding:
    item_id: str
    title: str
    kind: str  # "missing" or "changed"
    detail: str


@dataclass(frozen=True)
class CalendarCheck:
    target: Target
    findings: tuple[Finding, ...]
    checked: int
    warnings: tuple[str, ...] = ()


def _differences(remote: RemoteEvent, mapping: dict[str, Any], item_id: str) -> str | None:
    if not owned(remote, item_id):
        return "this app no longer owns the event in Google (guests, recurrence, locking or markers changed)"
    last = mapping["last_payload"]
    fields = [
        name
        for name in ("summary", "description", "start", "end", "colorId", "reminders")
        if not same_payload({name: remote.payload.get(name)}, {name: last.get(name)})
    ]
    return "edited in Google (" + ", ".join(fields) + ")" if fields else None


def check_calendar(store: Store, provider: Provider) -> CalendarCheck:
    """Explicit user-requested comparison of sent events with Google using ONE list request.

    Missing or changed events become conflicts to review; nothing is written to
    Google here. Events absent from the list are confirmed individually, so the
    per-event cost applies only to suspected deletions.
    """
    target = selected_target(store, provider)
    if store.clear_job(target.key):
        raise StaleState("Finish or cancel the pending calendar clear before checking the calendar")
    lister = getattr(provider, "app_events", None)
    if lister is None:
        raise ProviderError("This calendar connection cannot list events, so it cannot be checked.")
    listing = {event.id: event for event in lister(target)}
    findings, checked, known = [], 0, set()
    for item_id, key, mapping in store.mappings():
        if key != target.key:
            continue
        known.add(mapping.get("remote_id"))
        if mapping.get("pending") or mapping.get("deleted") or not mapping.get("last_payload"):
            continue
        item = store.item(item_id)
        if item.review_status == "removed":
            continue
        checked += 1
        remote = listing.get(mapping["remote_id"])
        kind, detail = "changed", None
        if remote is None:
            try:
                remote = provider.get(target, mapping["remote_id"])
            except NotFound:
                remote = None
            if remote is None:
                kind, detail = "missing", "deleted in Google (it can be recreated with a new ID)"
        if remote is not None:
            detail = _differences(remote, mapping, item_id)
        if detail:
            findings.append(Finding(item_id, item.title, kind, detail))
            _flag(store, target, item_id, mapping, detail)
        elif remote is not None:
            _settle(store, target, item_id, mapping, remote)
    extra = sum(1 for event in listing.values() if event.id not in known)
    warnings = (f"{extra} app event(s) on this calendar are not recorded by this workspace.",) if extra else ()
    logs.record("calendar_check", count=len(findings))
    return CalendarCheck(target, tuple(findings), checked, warnings)


def _settle(store: Store, target: Target, item_id: str, mapping: dict[str, Any], remote: RemoteEvent) -> None:
    """Every field this app manages matches: follow Google's current version and drop an old conflict flag."""
    settled = {**mapping, "version": remote.version}
    if str(mapping.get("outcome", "")).startswith("conflict"):
        settled["outcome"] = "checked: matches Google"
    if settled != mapping:
        try:
            store.save_mapping(item_id, target.key, settled, mapping)
        except StaleState:
            pass  # another process changed it; the next check reports the current state


def _flag(store: Store, target: Target, item_id: str, mapping: dict[str, Any], detail: str) -> None:
    flagged = {**mapping, "outcome": "conflict: " + detail}
    if flagged != mapping:
        try:
            store.save_mapping(item_id, target.key, flagged, mapping)
        except StaleState:
            pass  # another process changed it; the next check reports the current state
