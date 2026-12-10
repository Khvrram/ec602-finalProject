# Google Calendar setup

The app uses its own Desktop OAuth login. Your primary calendar works; a separate calendar is optional.

## Prepare Google Calendar

**Invited tester:** ask Khurram to add your Google account to the test audience and privately provide the platform's Desktop client JSON. Skip the Cloud project steps and continue with **Connect**. Your own account grants access; no password or account token is exchanged.

**Project owner or independent installation:**

1. Create/select a project in [Google Cloud Console](https://console.cloud.google.com/). Under **APIs & Services > Library**, enable **Google Calendar API**.
2. Open **Google Auth platform > Branding**, configure the app name and support/contact email, and choose the **External** audience. Keep publishing status **Testing** and add authorized accounts under **Audience > Test users**.
3. Under **Data Access**, add and save both scopes:

   ```text
   https://www.googleapis.com/auth/calendar.calendarlist.readonly
   https://www.googleapis.com/auth/calendar.events
   ```

4. Under **Clients > Create client**, choose **Desktop app**. Create a client for each platform being used, download its JSON and name it `google-desktop-windows.json` or `google-desktop-macos.json`. Keep the contents intact.

Google's [consent guide](https://developers.google.com/workspace/guides/configure-oauth-consent) and [Python quickstart](https://developers.google.com/workspace/calendar/api/quickstart/python) describe this setup. Use the two scopes above for this app's event-write workflow.

## Connect

Store the JSON outside the repository:

| Platform | Default path |
| --- | --- |
| Windows | `%LOCALAPPDATA%\SyllabusCalendar\credentials\google-desktop-windows.json` |
| macOS | `~/Library/Application Support/SyllabusCalendar/credentials/google-desktop-macos.json` |

Create those folders if needed, or use your own path. In **Connections > Sign in or reconnect**, confirm the file path, finish browser sign-in and approve both Calendar permissions. Select and approve a writable calendar. **Use saved login / choose calendar** reuses authorization after restart.

Refresh tokens stay in Windows Credential Manager or macOS Keychain. Reconnect if access expires or is revoked. Changing accounts requires selecting a calendar again; switching targets preserves mappings and events on earlier targets.

**Disconnect** removes the saved token and local connection. It leaves coursework, sync history and Google events/reminders intact. Workspaces sharing that client also lose saved authorization. Revoke the Google-wide grant separately through your account's third-party connections if desired.

## Sync and reminders

Follow [review and Sync](../USER_MANUAL.md#send-update-and-remove-events) and [reminders](../USER_MANUAL.md#reminders) in the manual. Each send requires a preview and confirmation. Drafts and undated work cannot be sent. Repeated Sync reconciles saved event IDs; a remote conflict needs review before an overwrite.

For a reminder trial, use a timed event at least ten minutes ahead with a one-minute reminder. Confirm and Sync before the alarm time, quit the terminal, and keep Google Calendar open in **Settings > Notification settings > Alerts**. Desktop/mobile notifications also need client and OS permissions; check Focus/Do Not Disturb. Record actual receipt and time, including missed attempts. See [Google's notification help](https://support.google.com/calendar/answer/37242).

Google delivers the reminder after Python exits. Existing Windows evidence covers browser Alerts with Calendar open; a native Mac trial is still pending. All-day alarm offsets preserve the course-local reminder instant across calendar time zones; an unrepresentable offset asks for correction.

For older app-created events, use the [confirmed clear command](../USER_MANUAL.md#clear-older-calendar-events). It filters the [event list](https://developers.google.com/workspace/calendar/api/v3/reference/events/list) by the app's private marker and verifies each conditional deletion; it never clears the whole calendar.

## API references

The [event resource](https://developers.google.com/workspace/calendar/api/v3/reference/events) defines dates, reminder limits and ETags. Updates use [conditional patches](https://developers.google.com/workspace/calendar/api/v3/reference/events/patch); the app uses event colors with `eventLabelVersion=0` and does not change calendar-wide settings. [Reminders](https://developers.google.com/workspace/calendar/api/concepts/reminders) are distinct from change-notification webhooks. ICS export follows [RFC 5545](https://www.rfc-editor.org/rfc/rfc5545).
