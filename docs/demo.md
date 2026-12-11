# Demo recording plan

Record **at most six minutes**, with the author narrating. Show the app, tests running
and actual code explained. The recorded video is at https://youtu.be/SGtS4OsP1qw; see the
[delivery record](delivery.md).

## Prepare

1. Use a reviewed commit with four passing CI jobs; record `git rev-parse HEAD`.
2. Prepare a separate workspace with DEMO 101 and DEMO 102 (colors 9 and 10).
   Connect Google off camera; keep credentials and unrelated events out of view.
3. Use `examples/demo-syllabus.txt` in DEMO 101. Its dates are fixed (December 2026):
   edit its copy to dates a few days after the recording, or the Sync preview will say the
   dates are in the past. Add an undated `Project report` in DEMO 102.
4. Plan Alpha's deadline at least ten minutes after the on-camera Sync, with reminder
   `1`. Follow the [reminder test](../USER_MANUAL.md#reminders); label any wait/cut.

## 5:50 timeline

| Time | Show |
| --- | --- |
| 0:00–0:20 | Purpose, commit and prepared courses/connection |
| 0:20–1:40 | Import; correct/keep Alpha, set Important/tag/reminder, confirm. Leave outline undated. Show source evidence and class-review bounds/exclusions. |
| 1:40–2:25 | Paste a future report date in DEMO 102; merge into the existing report and confirm all-day. Show one report remains. |
| 2:25–3:15 | Approve two Google creates; show dates, colors, tags and alarms. Repeat Sync: no changes. |
| 3:15–3:50 | Show Python closed and the actual reminder with observed time; label the elapsed-time cut. |
| 3:50–4:35 | Reopen, show Weekly review/Needs dates, mark Alpha Done, confirm/Sync and show its alarm removed. |
| 4:35–5:05 | Run `scripts/check.py` ([how, with or without `uv`](../CONTRIBUTING.md#check-and-commit)); show actual results. |
| 5:05–5:50 | Explain `eligible()`/`reminders()` in [domain.py](../syllabus_app/domain.py) and `test_only_confirmed_resolved_work_creates_or_updates` in [the sync tests](../tests/test_sync_workflow.py). State contributions, Codex assistance and remaining limits. |

## Finish

Delete only demo events through reviewed Sync and verify cleanup. Watch the full
export for readable text, audio, duration, test execution and code explanation.
Add the accessible video link to `REPORT.md` and fill the
[delivery record](delivery.md#final-delivery-record).

## Reference: rehearsal and code

Run an account-free terminal rehearsal:

```text
uv run --locked --no-sync python scripts/rehearse_demo.py --output output/demo-rehearsal-new
```

Choose a new output folder each time. This uses simulation and cannot prove live
Google/reminder delivery. The rehearsal uses a fixed clock (December 14, 2026), so the
example's fixed dates stay in the future for it. If `uv` is not found after automatic
setup, run `uv sync --locked` once through the [local uv path](installation.md#development-install),
then use the project's Python: `.venv/Scripts/python.exe scripts/rehearse_demo.py --output
output/demo-rehearsal-new` (Windows) or `./.venv/bin/python scripts/rehearse_demo.py ...` (Mac).
Each menu choice is selected by its label, so a renamed or removed menu entry fails
with a message listing the entries the menu offered.

Code path: [reading/OCR](../syllabus_app/sources.py) →
[extraction](../syllabus_app/extraction.py) → [domain](../syllabus_app/domain.py) →
[storage](../syllabus_app/store.py) → [sync](../syllabus_app/sync.py).
The [Google adapter](../syllabus_app/google.py) performs network operations;
[terminal prompts](../syllabus_app/terminal.py) collect approval.
