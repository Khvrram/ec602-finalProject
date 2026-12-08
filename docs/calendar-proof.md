# Calendar proof: setup and evidence

Tracked in [#17](https://github.com/Khvrram/ec602-finalProject/issues/17). **Live proof is pending.** The user confirmed that app-owned credentials/authorization do not exist yet and requested setup instructions while the other Sprint 1 tickets are completed. No calendar events have been created, no notification has been observed, and no provider is marked verified.

Implement the entire standalone proof client in Python, including Google OAuth and the Notion MCP transport/authorization. The same Python requirement applies to the production adapters and their tests.

## Prepare Google Calendar

1. Select/create a Google Cloud project and enable the Calendar API.
2. Configure the OAuth consent audience for the account that will test the app. For an external app in testing, include that account as a test user.
3. Create an OAuth client of type **Desktop app**. Save its downloaded JSON outside this repository, for example in a private `SyllabusCalendar/dev-auth` directory under the user's local application-data directory.
4. Provide the local path, not the file contents, keys or tokens. Prepare a writable test calendar owned by the tester, with no attendees or shared invitations.

The initial setup is documented in Google's [Python quickstart](https://developers.google.com/workspace/calendar/api/quickstart/python). The quickstart's read-only scope alone is insufficient for an event-write test. Use the [desktop OAuth flow](https://developers.google.com/identity/protocols/oauth2/native-app), with PKCE and a local callback, in the project's own client. Request only the scopes needed for calendar selection and the operations being tested; review any additional scope needed for label management.

## Prepare Notion Calendar

Choose a calendar account already visible in the Notion Calendar app and a calendar the tester can edit. The proof must establish a separate **user-authorized** connection for this project. A Notion database token or this chat's connector is not that connection.

The standalone client should follow Notion's [MCP client guide](https://developers.notion.com/guides/mcp/build-mcp-client): discover the server's OAuth metadata, validate the issuer/resource, register or reuse a client, then authorize with PKCE and state validation. Use the advertised redirect/registration requirements rather than guessing a callback URI. Keep tokens outside Git and implement refresh handling. The hosted transport is Streamable HTTP at `https://mcp.notion.com/mcp`.

After authorization, initialize the standalone session, inspect `tools/list`, and verify calendar tool availability. Notion's [calendar reference](https://developers.notion.com/guides/mcp/tools-calendars-reference) describes user-authorized calendar listing and event creation/update/cancellation. Workspace-owned connections do not establish the required user Calendar access. The overview alone does not verify the controls needed for course colors and reminders; inspect the returned schemas and test their behavior before designing the adapter.

No runnable login command is claimed in this sprint. Once the Google configuration path and test accounts are ready, implement and review the small standalone proof client; completing that live experiment remains part of #17.

## Controlled experiment

Use an explicitly selected test calendar and clearly prefixed test events with no attendees. Record the real calendar/provider identity privately; public evidence must omit tokens and personal account details.

1. List writable calendars and record the chosen account/calendar identity.
2. Create one all-day and one timed test event, read them back, update them, and verify the visible result.
3. Assign two test-course colors, change one, and confirm existing user settings remain intact. Google's [label guide](https://developers.google.com/workspace/calendar/api/guides/labels) requires `eventLabelVersion=1` for labels and owner access to define them; merge with existing label definitions rather than replacing unrelated entries. Record whether the chosen route uses labels, legacy colors, or another supported mechanism.
4. Set a near-future test reminder. Close the proof process, leave the calendar client's notifications enabled, and have the tester record actual receipt and time. A stored reminder setting does not prove delivery. Google's [event resource](https://developers.google.com/workspace/calendar/api/v3/reference/events) exposes per-event reminder settings and all-day/timed fields; those still require a live check.
5. Repeat through Notion alone, without a Google connection in this application. Verify the same required behavior or document a specific missing capability.
6. Connect both routes to the same underlying calendar and establish how identity can be compared. Names/titles alone are insufficient. Verify no second event is created by selecting both routes.
7. Clean up only the test events and any test-only labels created by the experiment. Record successful cleanup and any outstanding retry.

## Evidence matrix

| Requirement | Google | Notion |
|---|---|---|
| Independent login and writable calendar selection | Pending credentials | Pending authorization |
| All-day/timed create/read/update/cleanup | Not run | Not run |
| Course colors and preservation of other settings | Not run | Capability and live behavior unverified |
| Reminder received after terminal closes | Not run | Capability and live behavior unverified |
| Repeat operation / stable event identity | Not run | Not run |
| Shared underlying-calendar identity | Unverified across routes | Unverified across routes |

For each run, record the tested commit, provider/connection mode, operation, expected/actual result, redacted event reference, notification observation, and cleanup outcome. Keep raw credentials and private account responses local.

If a required behavior is unavailable, describe the exact schema/API response and supported alternatives for a product decision. Keep #17 and the affected release gate open; do not silently require an extra Google login for Notion-only use or substitute a Notion database.
