# Google Calendar setup

Your primary calendar works; a separate calendar is optional.
**Invited testers:** ask Khurram to invite your Google account and privately provide
the platform's Desktop client JSON, then skip to [Connect](#connect).

## Prepare Google Calendar

For the project owner or an independent installation:

1. In [Google Cloud Console](https://console.cloud.google.com/), select/create a
   project. Open **APIs & Services > Library** and enable **Google Calendar API**.
2. In **Google Auth platform > Branding**, set the app name and contact/support
   email. Choose **External**, keep status **Testing**, and add authorized accounts
   under **Audience > Test users**.
3. In **Data Access**, add and save both app scopes:

   ```text
   https://www.googleapis.com/auth/calendar.calendarlist.readonly
   https://www.googleapis.com/auth/calendar.events
   ```

4. In **Clients > Create client**, choose **Desktop app**. Create a client per
   platform, download each JSON and keep its contents intact.

These steps follow Google's [consent guide](https://developers.google.com/workspace/guides/configure-oauth-consent)
and [Desktop setup](https://developers.google.com/workspace/calendar/api/quickstart/python).
The scopes above match this app's read/write workflow.

## Connect

Store the JSON outside the repository, using the matching filename:

| Platform | Default path |
| --- | --- |
| Windows | `%LOCALAPPDATA%\SyllabusCalendar\credentials\google-desktop-windows.json` |
| macOS | `~/Library/Application Support/SyllabusCalendar/credentials/google-desktop-macos.json` |

1. Create the folders, or use another path.
2. Open **Google Calendar / connections > Sign in or reconnect**. Use **Browse** or
   enter the full JSON filename, not just its folder; Enter accepts the displayed path.
3. Sign in with your own account, grant both Calendar permissions, and select a
   writable calendar. Check the displayed account and destination before approving.

After restart, **Use saved login / choose calendar** reuses authorization. If access
expires or is revoked, reconnect. School/admin restrictions may need owner support.

## Sync and reminders

Use the manual's [Sync steps](../USER_MANUAL.md#send-update-and-remove-events),
[reminder test](../USER_MANUAL.md#reminders) and
[clear command](../USER_MANUAL.md#clear-older-calendar-events).
Google handles delivery with Python closed; the test must observe an actual notification.

## Reference

<details>
<summary>Authorization and disconnect behavior</summary>

Refresh tokens stay in Windows Credential Manager or macOS Keychain. Workspaces
sharing a client share its saved login. Disconnect removes that authorization,
not coursework, sync history or Google events/reminders. Revoke the Google-wide
grant separately in your account's third-party connections if desired.

Switching accounts requires calendar selection again. Earlier targets retain their
mappings and events.

</details>

### API references

[Events](https://developers.google.com/workspace/calendar/api/v3/reference/events) ·
[Conditional patches](https://developers.google.com/workspace/calendar/api/v3/reference/events/patch) ·
[Reminders](https://developers.google.com/workspace/calendar/api/concepts/reminders) ·
[Event listing](https://developers.google.com/workspace/calendar/api/v3/reference/events/list) ·
[ICS / RFC 5545](https://www.rfc-editor.org/rfc/rfc5545)

The adapter uses event colors with `eventLabelVersion=0`; it does not change
calendar-wide settings. All-day alarms preserve the course-local instant across
target zones; offsets outside provider limits require correction.
