# Google Calendar setup and use

The interactive app uses its own Google Desktop OAuth authorization. It works
independently of chat connectors. Windows and macOS are the target platforms;
follow [installation](installation.md) with Python 3.13, then run
`uv sync --locked` and `uv run --locked syllabus-calendar`.

## Connect

**Invited testers:** ask the project owner to add your Google account to the test
audience and privately provide the Desktop client JSON for your platform. Place
it as described below and sign into your own account. You do not need to create
a Cloud project, access the owner's Cloud console, or exchange account tokens.
See the [owner's handoff checklist](student-trial.md#prepare-the-handoff).

**Setting up your own project:** enable Calendar API, configure its audience and
download the platform clients using the detailed
[Cloud Console steps](calendar-proof.md#prepare-google-calendar). For an
External/Testing app, add authorized testers in **Audience > Test users** as
described by [Google](https://developers.google.com/workspace/guides/configure-oauth-consent).
Each user grants both requested permissions: calendar-list read access and event
read/write access. The app does not request permission to change calendar-wide settings.

Keep the downloaded file outside Git:

| Platform | Default file |
|---|---|
| Windows | `%LOCALAPPDATA%\SyllabusCalendar\credentials\google-desktop-windows.json` |
| macOS | `~/Library/Application Support/SyllabusCalendar/credentials/google-desktop-macos.json` |

In **Connections**, choose **Sign in or reconnect**, confirm the file path, and
complete Google's sign-in window. Select the intended account and grant both
Calendar permissions. Then select the primary calendar or another writable
calendar and approve the selection. You do not need to create a separate calendar.
**Use saved login / choose calendar** reuses authorization already on this machine.
The application remembers the client path and selection across restarts.

Only refresh tokens are stored, in Windows Credential Manager or macOS Keychain.
The shared credential namespace remains `SyllabusCalendar.GoogleProof` so the
Sprint 1 login continues working without asking for the same consent again.
The OAuth implementation now lives in the packaged app; the old proof command
is a compatibility entry point. Access tokens stay in memory. No plaintext token
fallback exists. Never paste tokens or client JSON contents into issues.

Reconnect when authorization expires, is revoked, or you want a different
account. Changing the signed-in account requires explicitly choosing its calendar
again. A target is identified by service, account and canonical calendar ID;
switching targets does not move or delete previously sent events. Choosing an old
target again reuses its mappings.

**Disconnect** removes this client's token from the native credential store and
clears the local connection. It preserves local work, mappings and Google events,
including reminders already scheduled there. It does not sign the browser out
or revoke Google's account-wide app grant. To revoke that grant, use your Google
account's third-party connection settings. Removing a shared client token also
disconnects other local workspaces using it.

## Review and Sync

Import or add work, review dates and source evidence, and confirm each item.
Press **Sync**, inspect the account/calendar, dates, colors, reminders and each
create/update/delete operation, then approve that exact preview. Drafts and Needs
dates are never sent. Editing confirmed work returns it to draft; confirm again.

Results show success, retry or conflict per item and a Google event link after
successful delivery. Course colors use Google's event-level palette and do not
alter the calendar's color. Importance, tags and done state are visible in the
event title/description. Created events are private, free, and have no attendees.
Updates preserve unrelated Google fields. Events with attendees, recurrence,
special types or locked state are not overwritten or deleted by this app.

On a network failure, preview and retry Sync. The pending operation and its
remote identity were saved before the write. A retry checks whether the write
already landed; it does not blindly create another event. Remote edits use ETag
conditions and produce a conflict. Inspect the event through **Review > Work
actions > Review remote conflict** before explicitly allowing a later local
overwrite. A missing event can be deliberately recreated. Recreation gets a new
remote ID because Google can retain deleted IDs; uncertain retries reuse the
original ID. Normal local edits retain the existing event identity.

## Reminders after the terminal exits

Google, rather than a Python timer, delivers the event's popup reminder. For a
browser test, keep `calendar.google.com` open and choose **Settings > Notification
settings > Alerts**. Desktop notifications additionally require browser/site and
OS permission. A mobile Calendar app needs its notification settings and OS
permissions enabled. Focus/Do Not Disturb can suppress delivery. Test your device;
writing an alarm to the API alone does not prove a notification appeared. See
[Google's notification help](https://support.google.com/calendar/answer/37242).

The application offers one reminder per item:

- Timed default: 24 elapsed hours before the start/deadline instant.
- All-day default: 09:00 on the previous day in the course's time zone.
- Override: 0–40320 minutes before the timed start or course-local all-day midnight;
  `-1` disables it and `default` restores the course rule.
- Done suppresses reminders; changing back to not done restores the saved preference.

Course defaults are editable under Courses. Item overrides are under Importance /
tags / done / reminder. Confirm the revised item and Sync to apply a change or
cancellation. Until then, a previously sent reminder remains active. Local
disconnect or closing the app does not cancel Google's reminders.

All-day events keep their calendar date and exclusive next-day end. Google anchors
their alarms to the destination calendar's midnight; the adapter adjusts the
minute offset to preserve the chosen course-local reminder instant. If different
time zones would require an offset outside Google's allowed range, Sync asks you
to adjust the reminder instead of silently shifting it. Timed events carry an
explicit IANA time zone; ambiguous/nonexistent DST times require correction.

The live Sprint 3 observation is documented in [the review record](sprint3-review.md).
It establishes browser Alerts with Calendar open and Python exited. It does not
claim notifications when every Calendar client is closed or native macOS delivery.

## Weekly review and ICS fallback

Choose any date in the desired week and a display time zone. A week runs Monday
through next Monday, with an option to hide done work. Overdue is evaluated as
of now, even when viewing a different week. Timed work is overdue at its due
instant; all-day work becomes overdue when its course-local date ends. Needs
dates stay separate. Failed/pending sync operations across all targets are shown,
including removed work whose deletion still needs retry. You can edit or mark
work done from the same view, then confirm and Sync.

**Export ICS** writes confirmed dated work across courses to a UTF-8 `.ics` file.
It includes stable local UIDs, revision sequences, UTC timed events, date-only
events with exclusive ends, escaped/folded text, and absolute alarm times.
It does not change mappings or connect an imported copy to direct Google Sync.
Calendar importers vary in alarm/color/update support; repeated imports can
duplicate events. Direct Sync is the supported path for managed updates and
verified reminders.

## API decisions

[Event reminders](https://developers.google.com/workspace/calendar/api/concepts/reminders)
are user-facing alarms, distinct from webhook change notifications. The
[event resource](https://developers.google.com/workspace/calendar/api/v3/reference/events)
documents reminder ranges, date shapes, cancellation and ETags. The app explicitly
uses `eventLabelVersion=0` for the established event color palette;
[version 1 labels](https://developers.google.com/workspace/calendar/api/guides/labels)
would require calendar-wide label management that this app does not need.
Updates use [conditional event patches](https://developers.google.com/workspace/calendar/api/v3/reference/events/patch)
and clear the previous date shape when changing all-day/timed representation.
ICS follows [RFC 5545](https://www.rfc-editor.org/rfc/rfc5545).
