# Google Calendar setup

Your primary calendar works; a separate calendar is optional.

**Every user needs a Google Cloud Desktop client** (a small JSON file that identifies
the app to Google). Either create your own below, which takes about ten minutes, or
use one an owner gives you: **invited testers** ask Khurram to add their Google
account as a test user and to send the Desktop client JSON privately, then skip to
[Connect](#connect). The app cannot sign in without one.

## Prepare Google Calendar

For the project owner or an independent installation:

1. In [Google Cloud Console](https://console.cloud.google.com/), select/create a
   project. Open **APIs & Services > Library** and enable **Google Calendar API**.
2. In **Google Auth platform > Branding**, set the app name and contact/support
   email. Under **Audience**, set the user type to **External**, keep the publishing
   status **Testing**, and add every Google account that will sign in under
   **Test users**. (Google rearranges this console; if a page is named differently,
   look for the user type, publishing status and test users.)
3. In **Data Access**, add and save both app scopes:

   ```text
   https://www.googleapis.com/auth/calendar.calendarlist.readonly
   https://www.googleapis.com/auth/calendar.events
   ```

4. In **Clients > Create client**, choose **Desktop app**, download the JSON and
   keep its contents intact. One Desktop client works on Windows and macOS.

These steps follow Google's [consent guide](https://developers.google.com/workspace/guides/configure-oauth-consent)
and [Desktop setup](https://developers.google.com/workspace/calendar/api/quickstart/python).
The scopes above match this app's read/write workflow.

## Connect

Store the JSON outside the repository. The filenames below are only the defaults the
app offers; **Browse** (which lists only `.json` files at this step) or a typed full path to
any filename works too, so one JSON can serve both platforms.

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
expires or is revoked, [reconnect](#when-sign-in-stops-working). School/admin
restrictions may need owner support.

### What you will see

While the app is in **Testing**, Google shows a warning that is expected:

1. The browser opens Google's sign-in. Choose your account. It must be a listed test
   user; otherwise Google stops with "Access blocked: ... has not completed the Google
   verification process" and "Error 403: access_denied". Ask the owner to add you.
2. **Google hasn't verified this app.** Choose **Continue** (some versions say
   **Advanced**, then **Go to _app name_ (unsafe)**). The app is your own project,
   so this is normal.
3. A permissions list names two Calendar permissions. Tick or approve **both**;
   the app needs both and will say so if one is missing.
4. The browser shows "Google returned a response" and you return to the terminal,
   which reports the signed-in account and lists writable calendars.

### When sign-in stops working

Google expires login tokens of apps in **Testing** after about **7 days**. After
that, Sync or the saved login fails with a reconnect message (Google calls the cause
`invalid_grant`). Your coursework is not affected. Choose
**Google Calendar / connections > Sign in or reconnect** and approve again; the
client JSON and calendar choice stay.

To avoid weekly sign-ins, the owner of the Cloud project can change the publishing
status to **In production** on the Audience page. Google's rules for unverified
apps with sensitive scopes (a 100-user cap and the same warning screen) then apply;
tokens stop expiring weekly. Check Google's current
[consent-screen guide](https://developers.google.com/workspace/guides/configure-oauth-consent) first. Revoking access
in your Google Account, removing yourself as a test user or an organization
restriction also ends access; reconnecting after the last two needs the owner.

## Sync and reminders

Use the manual's [Sync steps](../USER_MANUAL.md#send-update-and-remove-events),
[reminder test](../USER_MANUAL.md#reminders) and
[clear command](../USER_MANUAL.md#clear-older-calendar-events).
Google handles delivery with Python closed; the test must observe an actual notification.

## Reference

### Where your login is stored

Refresh tokens stay in Windows Credential Manager or macOS Keychain, never in the
workspace folder. Workspaces sharing a client share its saved login. Disconnect removes
that authorization, not coursework, sync history or Google events/reminders. Revoke the
Google-wide grant separately in your account's third-party connections if desired.

Switching accounts requires calendar selection again. Earlier targets retain their
mappings and events. To delete a stored login by hand, see [Uninstall](installation.md#uninstall).

### API references

[Events](https://developers.google.com/workspace/calendar/api/v3/reference/events) ·
[Conditional patches](https://developers.google.com/workspace/calendar/api/v3/reference/events/patch) ·
[Reminders](https://developers.google.com/workspace/calendar/api/concepts/reminders) ·
[Event listing](https://developers.google.com/workspace/calendar/api/v3/reference/events/list) ·
[ICS / RFC 5545](https://www.rfc-editor.org/rfc/rfc5545)

The adapter uses event colors with `eventLabelVersion=0`; it does not change
calendar-wide settings. All-day alarms preserve the course-local instant across
target zones; offsets outside provider limits require correction.
