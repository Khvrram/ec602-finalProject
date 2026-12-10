# Student trial results template

**Status: NOT RUN.** Copy this form for a real session. Empty cells are unknown.

- Anonymous participant ID:
- Trial scope: Mac acceptance + outside-student trial / outside-student trial on Windows / other (describe):
- Participant did not implement the app: yes / no:
- Date and observer:
- Observation method: in person / screen sharing / written account; assistance given during setup:
- Commit/PR tested:
- OS version / architecture / Python:
- uv version:
- Installation route and time needed:
- Google calendar client (browser/app/device; omit account address):
- Primary or other writable calendar:

## Native platform checks

Fill the Mac rows for a combined Mac/student session. Windows results do not
replace Mac evidence. Use **not run** for missing evidence; retain initial failures.

| Check | Pass / fail / not run | Actual result / final output / error |
| --- | --- | --- |
| Clean install from recorded revision | | |
| Shared tests/type checks (`scripts/check.py`) | | |
| Fresh wheel, real OCR and installed CLI (`scripts/verify_install.py`) | | |
| Original PDF identity/routes (`scripts/verify_samples.py`) | | |
| Original PDFs and no-syllabus workflow (`scripts/verify_local_workflow.py`) | | |
| Google OAuth browser completes | | |
| Quit/relaunch, same target and saved native authorization | | |

## Student workflow

| Task | Unassisted / assisted / failed / not run | Observation and assistance given |
| --- | --- | --- |
| Install and launch | | |
| Import and correct source work | | |
| Class preview/details, office-hour exclusion and cancellations | | |
| Dated sessions take priority; reimport does not duplicate classes | | |
| Importance, tags and reminders | | |
| Needs dates and restart | | |
| No-syllabus report gets later date | | |
| Course colors and weekly review | | |
| Google selection, preview and visible events | | |
| Native saved-login reuse after restart | | |
| Repeat Sync has no duplicates | | |
| Closed-terminal reminder arrives | | |
| Done cancels; edit updates same event | | |
| Reimport preserves local corrections | | |
| Only trial events cleaned up | | |

- Reminder expected time and time zone:
- Reminder observed time, client/device, terminal-closed confirmation:
- Calendar remained open; computer awake; Alerts/desktop setting and relevant OS/browser permissions:
- If missed, retry setup and actual result (keep the first failure):
- Student's words: what was clear, what was confusing, what they would change:
- Observer's explanation of any assistance:
- Blocking defects and linked GitHub issues:
- Retest commit/date, affected tasks and actual results:
- Native Mac OAuth / Keychain reconnect evidence, if applicable:
- Deadline counts before cleanup (4 saved items, 2 Google events); class-session counts separately:
- Cleanup result:
- Unrelated events/settings unchanged, if observed (no private details):
- Decision for #7 (Mac gate) and evidence still missing:
- Decision for #8 (usability) and evidence still missing:
- Acceptance decision and remaining gates:

Do not include credential JSON, tokens, email addresses, raw coursework, or
unrelated calendar screenshots. Redact these before posting the report to GitHub.
