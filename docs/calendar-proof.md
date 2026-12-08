# Google Calendar proof: setup and evidence

Tracked in [#17](https://github.com/Khvrram/ec602-finalProject/issues/17). **Live capability proof passed on Windows.** Both Desktop client files were validated; independent login, all-day/timed event operations, visible course colors, stable identity, interrupted-operation recovery, observed browser reminder delivery, and cleanup passed against the primary Google calendar. The first reminder was not received; a fresh test with Calendar open in its existing Alerts mode produced an observed alert and event-specific reminder banner after the Python process exited. Both runs were cleaned up. See [the review and evidence record](google-proof-review.md), including the limits of this experiment. Google Calendar is the only service in scope.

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

The standalone Python proof is now runnable from the checkout. Client files identify the app; login authorizes an account. Refresh tokens are stored in Windows Credential Manager or macOS Keychain under `SyllabusCalendar.GoogleProof`, with no plaintext fallback. Access tokens remain in memory. The proof uses the current platform's client by default; `--client PATH` can select a downloaded file explicitly.

## Run the standalone proof

Run these commands from the repository root on Windows or macOS:

```text
uv sync --locked
uv run --locked --no-sync python -m scripts.google_auth validate
uv run --locked --no-sync python -m scripts.google_auth login
uv run --locked --no-sync python -m scripts.google_proof prepare --calendar primary --lead-minutes 10
```

Login opens Google's browser consent screen. Approve both Calendar permissions. The callback listens only on `127.0.0.1` with a random port and uses PKCE. A denied/expired login or missing permission produces a recoverable error; run login again when needed.

`prepare` reads the canonical account/calendar, event palette, calendar settings, and only IDs/versions of unrelated events in the test window. It saves two generated event IDs before any remote write. The plan is private local data under the platform's `SyllabusCalendar/proof` directory, outside Git. Review the selected target and displayed reminder time, then replace `RUN_ID` below with the printed ID:

```text
uv run --locked --no-sync python -m scripts.google_proof apply --run RUN_ID --yes --interrupt-after-first
uv run --locked --no-sync python -m scripts.google_proof apply --run RUN_ID --yes --lose-insert-response
uv run --locked --no-sync python -m scripts.google_proof apply --run RUN_ID --yes
uv run --locked --no-sync python -m scripts.google_proof apply --run RUN_ID --yes
uv run --locked --no-sync python -m scripts.google_proof verify --run RUN_ID
```

The first two commands deliberately stop (Python exit code 3): once after the first completed event and once after Google accepts the next insert but before its result is recorded. These are controlled failure probes. The next command reconciles the same IDs; the repeated apply and verify must produce no additional event writes. On a genuine timeout, retain the plan and resume it; do not start a new run to recover an uncertain operation.

The two events are private, transparent/free, and have no attendees. The all-day event is tomorrow, with an exclusive next-day end and no reminder. The timed event has a one-minute popup reminder and a 15-minute display duration. The two courses have different colors; one color is changed during the update test. Calendar-wide settings are never written.

Let the proof command exit before the reminder is due. For browser notifications, leave Google Calendar open, enable its notification setting, and allow the browser/site to show notifications; see [Google's notification instructions](https://support.google.com/calendar/answer/37242?hl=en). The Python terminal does not need to remain open. Actual receipt must be reported by the tester, separately from the API read-back. Once observed, record the real timestamp and client, replacing the uppercase placeholders:

```text
uv run --locked --no-sync python -m scripts.google_proof observe --run RUN_ID --colors-visible --terminal-was-closed --received-at ACTUAL_ISO_TIMESTAMP_WITH_OFFSET --notification-client "ACTUAL_APP_OR_DEVICE"
uv run --locked --no-sync python -m scripts.google_proof cleanup --run RUN_ID --yes
```

Cleanup verifies the saved IDs, private app/run markers, absence of guests, expected fields, and remote versions. Conditional writes reject concurrent edits. If an event changed manually, the command stops for review instead of discarding the change. Repeat cleanup after a network failure; never clean up by title matching. Keep the private plan until cleanup is confirmed.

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
| Validate app client files | Both valid; distinct platform client IDs in the same project |
| Independent login and primary/writable calendar selection | Passed on Windows; native refresh-token storage and later process reuse verified |
| All-day/timed create/read/update/cleanup | Passed live for both runs; repeated cleanup is safe; removal also verified in Calendar |
| Course colors and preservation of other settings | API/settings checks passed; user screenshot and browser confirm Grape all-day and Sage timed events |
| Reminder received after terminal closes | Passed in the fresh browser test: active JavaScript alert and event-specific reminder banner, with the Python process exited; first failed observation remains in the review record |
| Repeat operation / stable event identity / partial retry | Passed live, including interrupted batch and simulated lost insert response |

For each run, record the tested commit, operating system, selected Google calendar, operation, expected/actual result, redacted event reference, notification observation, and cleanup outcome. Keep raw credentials and private account responses local.

If a required Google behavior is unavailable, describe the exact API response and supported alternatives for a product decision. Keep #17 and the affected release gate open until the required behavior is demonstrated.

This experiment is separate from the production adapter (#6), full local sync coordinator (#5), and final Windows/macOS validation (#7). The live run is on Windows; macOS client-file validation and deterministic tests do not constitute a Mac browser/Keychain/notification trial. Intel Mac dependency compatibility remains tracked in #7.
