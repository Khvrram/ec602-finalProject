# Sprint 1 Google proof review

Ticket: [#17](https://github.com/Khvrram/ec602-finalProject/issues/17). Run date: 2026-12-08, America/New_York. **Live capability checks passed, including the observed reminder retest and cleanup.** Commit/PR and exact-head CI evidence are linked from the ticket.

## Design

The proof stays in `scripts/`, outside the production extractor. `google_auth.py` validates downloaded Desktop clients, performs library-managed OAuth with PKCE and a loopback callback, and stores only the refresh token in the native credential store. `google_proof.py` separates typed run/event state, payload construction, the HTTP boundary, and the experiment coordinator. A small protocol allows meaningful failure tests without personal accounts.

The write-ahead plan records canonical account/calendar IDs and generated event IDs before an insert. Recovery reads those same IDs, checks private app/run ownership, and reconciles an already-accepted operation. Per-event checkpoints preserve completed operations after an interrupted batch. Updates/deletions use `If-Match`; ownership, guest, payload, and version checks prevent accidental changes to unrelated or externally edited events. The proof is not a substitute for Sprint 2's persistent user workflow or Sprint 3's production adapter.

## Live evidence

The Windows and macOS client JSON files passed structure/Google-endpoint validation. Their IDs are distinct and their Cloud project is the same. Values were never printed, added to source, or published. The user completed browser consent for the Windows Desktop client, and later processes refreshed access from Windows Credential Manager independently of chat connectors.

Redacted run reference: `ec875991`. The destination was the user's primary calendar, resolved to its canonical ID, using `America/New_York`. Private plan/account/event data stays outside Git.

| Check | Actual result |
|---|---|
| All-day and timed create/read/update | Passed; the all-day event has an exclusive next-day end; timed duration is 15 minutes |
| Course colors | Two different event colors read back; the all-day course color was changed during update. User screenshot confirms the purple all-day and green timed events |
| Reminder | Google stored a popup one minute before the timed event, expected at 04:04:46 Eastern. The user reported no notification; that attempt failed the delivery check. The successful fresh test is recorded below |
| Process independence | Apply and verify processes exited before the scheduled reminder; the successful fresh browser observation is recorded below |
| Partial batch | Intentionally stopped after the first completed event, then resumed the pending event |
| Lost response | Intentionally discarded the second insert result after acceptance; restart reconciled its saved ID |
| Repeat operation | Repeated apply and verify read the same two event IDs/versions; no duplicate event was created |
| Calendar settings | Same relevant settings before/after; no calendar-setting write endpoint is used |
| Unrelated events | Zero pre-existing events in the bounded live test window; its ID/version snapshot stayed unchanged. Protection of nonempty unrelated data is covered by synthetic tests, not claimed as a live populated-calendar trial |
| Cleanup | Passed after the first observation; both saved event IDs were removed and preservation checks passed |

## Observed reminder retest

After the user signed into the separate in-app browser, Calendar's General settings showed **Alerts** and the RSVP-only notification filter was unchecked. No notification preference or calendar-wide setting was changed. The prompt offering desktop notification permission was dismissed; this experiment used the existing in-window alert mode.

The first run was cleaned up, then a fresh run, redacted reference `8e13bb72`, was prepared for the same primary calendar. Apply, repeated apply, and verify passed and exited before the reminder. The browser showed the two new events with Grape and Sage colors; the timed event's details explicitly showed **1 minute before**, Private visibility, and Free availability.

The reminder was scheduled for 04:31:56 Eastern, before the 04:32:56 timed event. The browser subsequently reported an active JavaScript alert. After it was acknowledged, the page displayed `4:32am [Syllabus Calendar Test 8e13bb72] [Course B] timed — updated` with **Notify me again in 5 minutes** and **Close** controls. This is direct observed notification evidence, not an inference from the API's reminder fields. It was observed in the 04:32–04:35 window and recorded by 04:35:24 Eastern; the exact arrival second was not instrumented.

The Python proof processes had exited, and the calendar tab remained open. The first missed notification's cause is not established; the successful retest establishes delivery under these known browser conditions, not delivery with every Calendar client closed. Browser alerts require Calendar to remain open. Desktop notification permission, mobile delivery, and native macOS login/reminders are not claimed by this test.

Cleanup and repeated cleanup passed for the fresh run. The calendar's visible week then contained no test events. Relevant calendar settings remained unchanged. Both private run records are retained locally outside Git; no account address, canonical calendar ID, remote event ID, token, or raw screenshot is published here.

The live script SHA-256 values are:

```text
scripts/google_auth.py   16ff52de79caa96da0bd3cddacfc6581be7e8aa81201e8745a3a81f066a996d6
scripts/google_proof.py  0ac515e33c75b38538b17400c98cf498ce88ec56fb507f62f81e37e773022199
```

These identify the exact source used before committing. The eventual PR must contain these same source files or record any changes and repeat affected verification.

## Checks and review

`uv run --locked --no-sync python scripts/check.py` passed 39 tests, project-wide type checks, and Git whitespace checks before the live experiment. Tests use synthetic clients/accounts and cover PKCE/loopback setup, denied scopes, platform paths, write-ahead failure, restart after an unknown insert result, interrupted batches, ownership and guests, conditional-write races, external edits, account changes, missing events, old reminders, time-zone transitions, preservation, and repeat cleanup.

The subsequent boundary review added denied/timed-out login, lost update/delete responses, HTTP 401/403/429/redirect errors, and paginated-calendar tests. The same shared command then passed **49 tests in 3.29 seconds**, type checking, and Git whitespace checks. The two live script hashes above are unchanged; these additions only extend the tests.

Review caught two concrete problems before the live event writes: adding duration in local time could produce the wrong instant at a daylight-saving fold; and accepting an already-matching event could absorb an external version change before cleanup. Duration is now computed in UTC, and updated/verified events must keep their recorded version. Regression tests cover both cases. Initial type-check findings in palette typing and a synthetic test payload were corrected.

A separate full diff review covered both modules, both test files, dependencies, ignore rules, README, setup guide, AI log, and this record. Generated lockfile checks confirmed that existing dependency records were unchanged, added artifacts use PyPI's official host with SHA-256 hashes, and only the root requirements/new dependencies changed. A scan against the actual local client values and saved tokens found none in the proposed diff. Local documentation links resolve.

Visible colors, observed reminder delivery with the proof process exited, and cleanup passed before committing. Exact-head Windows/macOS CI is required after committing and before merge; its evidence belongs in the linked PR/ticket. Native macOS login/Keychain/reminder behavior and Intel Mac dependency compatibility remain part of the full platform gate in #7; this Windows experiment does not claim those checks.
