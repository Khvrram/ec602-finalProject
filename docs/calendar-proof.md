# Google Calendar proof: setup and evidence

Tracked in [#17](https://github.com/Khvrram/ec602-finalProject/issues/17). **Live proof is pending.** Google Calendar is the only service in scope. The two expected client JSON files are present at the agreed local Windows paths; only their existence has been checked. Their contents have not been validated, no app login has run, and no test event or notification has been verified.

Implement the entire standalone proof client in Python, including Google OAuth. The same Python requirement applies to the production adapter and its tests.

## Prepare Google Calendar

1. Open [Google Cloud Console](https://console.cloud.google.com/), sign in, then use the project selector to create/select a project named **Syllabus Calendar**.
2. Open **APIs & Services > Library**, search for **Google Calendar API**, open it, and select **Enable**. Keep this project selected for the following steps.
3. Open **Google Auth platform > Branding > Get started**. Enter **Syllabus Calendar** as the app name and your email for support/contact. Choose **External** for the testing audience, review the terms, and finish creating the configuration.
4. Under **Audience**, keep publishing status **Testing**. Under **Test users > Add users**, add the Google account you will use for the calendar test. Add the outside tester later when needed. See Google's [consent configuration guide](https://developers.google.com/workspace/guides/configure-oauth-consent).
5. Under **Data Access > Add or remove scopes**, add the two scopes below, then update/save. They cover calendar selection and event read/write tests. Test colors and reminders at event level without changing calendar-wide settings.
6. Under **Clients > Create client**, choose **Desktop app** and name it **Syllabus Calendar Windows**. Leave the optional AI-powered-agent setting unchecked: this is a user-operated terminal application. Create the client, download its JSON, and rename the downloaded file to `google-desktop-windows.json` without editing its contents.
7. Repeat step 6 for **Syllabus Calendar macOS**, saving `google-desktop-macos.json`. Google's [Python quickstart](https://developers.google.com/workspace/calendar/api/quickstart/python) calls for a separate client ID per platform. Both clients belong to the same Cloud project.

Initial scopes ([Google's scope reference](https://developers.google.com/workspace/calendar/api/auth)):

```text
https://www.googleapis.com/auth/calendar.calendarlist.readonly
https://www.googleapis.com/auth/calendar.events
```

Save the JSON files outside Git. These are client configurations; the app will obtain account tokens later through sign-in.

| Machine | Credential folder |
|---|---|
| Windows | `%LOCALAPPDATA%\SyllabusCalendar\credentials` |
| macOS | `~/Library/Application Support/SyllabusCalendar/credentials` |

On Windows, use File Explorer's address bar to open `%LOCALAPPDATA%`, then create `SyllabusCalendar\credentials` if needed. Put both downloaded files there for development. When testing on a Mac, place its `google-desktop-macos.json` in the macOS folder; use Finder's **Go > Go to Folder** to open `~/Library/Application Support`, then create `SyllabusCalendar/credentials` if needed. Supply only file paths in chat or issues; keep JSON contents and tokens private.

Your existing primary Google calendar is a valid destination. A separate test calendar is optional, not a setup prerequisite. Select the primary calendar explicitly in the preview and confirm the account/calendar before writing. Google's [event creation reference](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert) supports the account-relative `primary` keyword; resolve and persist the actual calendar ID for mappings and cleanup.

Implementation must use the [desktop OAuth flow](https://developers.google.com/identity/protocols/oauth2/native-app), with PKCE and a local callback, in the project's own Python client. Do not copy the quickstart's read-only scope as the event-write configuration. Store account tokens separately using platform-appropriate protection; no account token is downloaded manually from the Cloud console.

No runnable login command is claimed yet. Validate the local Google client configuration, then implement and review the standalone Python proof client and complete its browser sign-in. Client JSON files identify the app; they do not establish account authorization. Completing that live experiment remains part of #17.

## Controlled experiment

Use the explicitly selected primary or other writable Google calendar. Test events have a unique `[Syllabus Calendar Test <run>]` prefix, no attendees, private visibility, and transparent availability. Save their canonical calendar/event IDs and a private app/run marker before continuing. A title prefix alone never authorizes cleanup. Record account/calendar identity privately; public evidence omits tokens and personal account details.

1. List writable calendars and record the chosen account/calendar identity.
2. Create one all-day and one timed test event, read them back, update them, and verify the visible result.
3. Assign different event colors to the two test courses, update one, and verify the visible result. Start with Google's supported `colorId` field and `eventLabelVersion=0`; the [event creation reference](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert) describes that behavior. Do not alter calendar-wide color/label definitions, sharing settings, or unrelated events.
4. Set a near-future test reminder. Close the proof process, leave the calendar client's notifications enabled, and have the tester record actual receipt and time. A stored reminder setting does not prove delivery. Google's [event resource](https://developers.google.com/workspace/calendar/api/v3/reference/events) exposes per-event reminder settings and all-day/timed fields; those still require a live check.
5. Repeat the planned operation and simulate/reconcile a retry. Verify the same remote identity is retained and a successful operation is not duplicated after a partial batch failure.
6. Clean up only saved test event IDs whose private app/run marker matches this experiment. Verify unrelated events and calendar settings remain unchanged. Record successful cleanup and any outstanding retry.

## Evidence matrix

| Requirement | Google |
|---|---|
| Validate app client files | Present locally; contents not yet validated |
| Independent login and primary/writable calendar selection | Not run |
| All-day/timed create/read/update/cleanup | Not run |
| Course colors and preservation of other settings | Not run |
| Reminder received after terminal closes | Not run |
| Repeat operation / stable event identity / partial retry | Not run |

For each run, record the tested commit, operating system, selected Google calendar, operation, expected/actual result, redacted event reference, notification observation, and cleanup outcome. Keep raw credentials and private account responses local.

If a required Google behavior is unavailable, describe the exact API response and supported alternatives for a product decision. Keep #17 and the affected release gate open until the required behavior is demonstrated.
