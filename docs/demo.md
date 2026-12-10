# Demo recording plan

Record **at most six minutes**, with Khurram narrating. Show the actual app, tests running and code explained. The [course instructions](https://curl.bu.edu/ec602/fall2026/assignments/project#the-demonstration) and [delivery checklist](delivery.md) govern final submission. The video is not recorded yet.

## Prepare

1. Use a reviewed commit whose four CI jobs passed; record `git rev-parse HEAD`.
2. Create a separate workspace with two courses, DEMO 101 and DEMO 102, in the intended year/time zone. Set colors 9 and 10. Connect Google off camera; primary works. Keep credentials and unrelated events out of view.
3. In DEMO 102, manually save an undated `Project report`. Use `examples/demo-syllabus.txt` for DEMO 101. Move Alpha's date/time at least ten minutes into the future, set reminder `1` and confirm before Sync; the sample dates are fixed examples.
4. Keep Calendar open in Alerts mode. Capture a real reminder after quitting Python; label any elapsed-time cut. If it is missed, troubleshoot and retry instead of substituting alarm settings.

Use the menu steps in the [manual](../USER_MANUAL.md). Run an account-free rehearsal first:

```text
uv run --locked --no-sync python scripts/rehearse_demo.py
```

It exercises the terminal with synthetic inputs and a simulated provider; it does not demonstrate live delivery.

## 5:50 timeline

| Time | Show and explain |
| --- | --- |
| 0:00–0:20 | Name, purpose, commit and prepared courses/connection. Explain that this is a Python terminal app. |
| 0:20–1:40 | Import the demo text. Correct Alpha's date, keep it, mark Important, add tag `demo` and reminder `1`, then confirm. Leave Project outline in Needs dates. Show source evidence and explain that imports are proposals. Briefly show the class-meeting menu: dated rows first, weekly fallback, confirmed bounds and cancellations. |
| 1:40–2:25 | Select DEMO 102. Paste `Project report due December 20, 2026.` with an appropriate future date. Match it to the existing undated report, accept the date and confirm all-day. Show that one report remains. |
| 2:25–3:15 | Preview/approve the two Google creates. Show actual events, colors, tags and times. Repeat Sync: no changes. Explain saved identities and retry reconciliation. |
| 3:15–3:50 | Show Python closed and the actual event-specific reminder, with its observation time and labeled wait. Explain the Calendar client's role. |
| 3:50–4:35 | Reopen the same workspace. Show Weekly review and Needs dates. Mark Alpha done, confirm and Sync; show the same event with Done and its alarm removed. |
| 4:35–5:05 | Run `uv run --locked --no-sync python scripts/check.py` on screen. Show the actual pytest and type-check results; distinguish automated tests from live observations. |
| 5:05–5:50 | Explain `eligible()` and the `reminders()` guard in `syllabus_app/domain.py`, then `test_only_confirmed_resolved_work_creates_or_updates` in `tests/test_sync_workflow.py`. State sole membership, Codex assistance and actual remaining limitations. |

## Finish

Remove only demo items through reviewed deletion Sync, repeat Sync and verify cleanup before discarding the workspace. Watch the exported video throughout; check duration, audio, readable text, test execution and code explanation. Put the accessible video link in `REPORT.md` and fill the [delivery record](delivery.md#final-delivery-record).

Be ready to trace an item through [reading/OCR](../syllabus_app/sources.py), [extraction](../syllabus_app/extraction.py), [domain rules](../syllabus_app/domain.py), [storage](../syllabus_app/store.py) and [sync](../syllabus_app/sync.py). The [Google adapter](../syllabus_app/google.py) owns network effects; the terminal owns prompts.
