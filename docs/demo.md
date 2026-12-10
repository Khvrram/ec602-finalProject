# Terminal-to-calendar video demo

Preparation for [#10](https://github.com/Khvrram/ec602-finalProject/issues/10).
This is a storyboard and runnable rehearsal, not the final video. The
[course instructions](https://curl.bu.edu/ec602/fall2026/assignments/project#the-demonstration),
checked on December 9, allow **at most six minutes**; the limit changed from
five on December 8. The video must show the app doing what its user needs,
tests running, and actual code explained on screen. Khurram, the sole member,
must narrate it. Final recording waits for the Mac/student acceptance gates and
any fixes; see [delivery](delivery.md).

## Rehearse locally

From the repository after `uv sync --locked`, on Windows or macOS:

```text
uv run --locked --no-sync python -m scripts.rehearse_demo --output "output/demo rehearsal"
```

The output folder must be new. The Python helper drives the actual terminal
menus against a local simulated calendar, using the synthetic
[demo source](../examples/demo-syllabus.txt). It writes `transcript.txt`,
`summary.json`, a copy of that source and a retained SQLite `workspace/`.
The summary records the checkout commit and whether it had uncommitted changes.
The six chapters exercise import/correction/confirmation; no-syllabus manual
work; a later-date merge; initial and repeated Sync; weekly review/done/reminder
cancellation; then restart/re-import without losing edits.

Expected final state: **2 courses, 3 saved items, 1 Needs date item, 2 simulated
events, 0 repeat operations**. The manual Project report keeps its local ID when
receiving a date. Assignment Alpha remains Important, tagged `demo`, and Done;
its simulated alarm is off. DEMO 101 uses Blueberry (9); DEMO 102 uses Basil (10).
The helper uses a fixed clock, December 14, 2026 at noon Eastern. Its simulated
calendar cannot demonstrate Google delivery or notifications; it is not a video.

Open `transcript.txt` to follow the exact prompts. To inspect the resulting state:

```text
uv run --locked syllabus-calendar --simulate --data-dir "output/demo rehearsal/workspace"
```

The interactive app uses the actual clock, so overdue labels may differ from
the fixed-clock transcript. For a fresh manual practice run, choose a different
new `--data-dir`; create the courses below and import the source yourself. Never
remove a prior workspace just to rerun the helper: use a new `--output` name.

## Prepare the final take

1. Finish the acceptance and review steps in [the delivery checklist](delivery.md),
   record the clean commit, and use its locked install. Set a legible terminal
   font and record at a size where the calendar date/time and terminal
   confirmation are readable.
2. Create a separate local workspace, for example
   `uv run --locked syllabus-calendar --data-dir "output/final demo"`.
   Use real Google mode for the final take. Create DEMO 101 and DEMO 102, confirm
   the year and `America/New_York`, and set colors 9 and 10. State that these
   courses and the connection were prepared before recording.
3. In DEMO 102, use **Import / Add work > Add manually** for `Project report`,
   kind `assignment`, date `-`, then save. It must still be undated before the
   take. No source file is required for this course.
4. Complete [Google setup](google-calendar.md) off camera. Select the intended
   writable calendar; primary is supported. Keep Calendar open in Alerts mode
   and check its displayed time zone. Keep credentials and unrelated event
   details out of the recording. Start with no sent demo events.
5. Use `examples/demo-syllabus.txt` for the quick import. Its dates are fixed
   examples, not future reminder promises. During review, change Alpha to an
   explicit future date/time **at least ten minutes ahead of the first Sync**,
   set a **one-minute** reminder, and confirm. Refresh it if preparation takes
   too long. Use a matching explicit year and date in the later announcement.
6. Capture the real reminder after quitting the terminal, with Calendar still
   open. Save this clip for its marked place in the timeline; label the elapsed
   wait and show the actual observation time. Do not substitute a screenshot of
   alarm settings for a received notification. If it does not arrive, troubleshoot
   and repeat before recording the final evidence.

## Timeline and narration

These allocations total **5:50**, leaving ten seconds below the course limit.
Speak while navigating; trim idle navigation
and label the reminder time jump. Keep actual previews, results and received
notification visible. The script below is suggested narration, not a claim that
the final acceptance trials or recording already occurred.

| Time | On screen and actions | Suggested narration |
| --- | --- | --- |
| 0:00–0:20 | Title, exact short commit, prepared courses and selected Google target. | “I’m Khurram Valiyev. Syllabus to Calendar is a Python terminal app for reviewing coursework and sending approved deadlines to Google Calendar. I prepared these two courses and the connection before recording. This demonstration uses the version shown here.” |
| 0:20–1:40 | DEMO 101: **Import / Add work > PDF or UTF-8 text/Markdown**, enter the demo source path. **Review > Import proposals**, select Alpha, **Correct proposal before keeping or merging**, set the future date/time and no explicit end (`-`), then save. Reopen Alpha in Import proposals and choose **Keep as new draft**. Keep Project outline undated. **Review > Saved work > Alpha > Importance / tags / done / reminder**: yes, `demo`, no, `1`, save. **Confirm date and representation** and accept the displayed representation. | “Imports are proposals, not calendar writes. The original line and source remain visible while I correct this deadline. A single-time deadline uses a clearly shown display duration. I’m marking it Important, adding a tag and choosing a one-minute reminder. Course color is separate from importance. I explicitly confirm the date, zone and alarm. The project outline has no date, so it stays in Needs dates.” |
| 1:40–2:25 | Select DEMO 102; show the manual Project report in **Needs dates**. Paste `Project report due December 17, 2026.` with a suitable explicit future date instead, then `.`. **Review > Import proposals > Match to existing work > Project report > Accept proposed date/time**, save; confirm the saved report. | “This course has no syllabus. I saved a manual report without inventing a date. Now a later announcement supplies one. Matching the proposal is my decision; accepting its date keeps the same task and its organization. A missing time becomes all-day only after I review that representation.” |
| 2:25–3:15 | **Sync**: show two creates, exact selected calendar, colors and reminders; approve. Open the two real Google events, showing Blueberry/Basil and event details. **Sync** again: no approved changes. | “Sync shows exactly what will be written to this calendar. Only the two confirmed dated items are included. The real events carry the course colors and readable labels. Running Sync again proposes nothing. If a reply is lost, persisted operations and event identities let a retry reconcile the existing write.” |
| 3:15–3:50 | Quit the terminal. Clearly labeled later clip: matching Google alert/banner, event title and observation time; Calendar remains open. | “The terminal is closed. This is the notification actually received for Assignment Alpha after the displayed wait. Google delivers it through the configured Calendar client; no Python background timer is running. Stored alarm settings alone would not prove delivery, and this observation does not promise exact arrival times on every device.” |
| 3:50–4:35 | Reopen the same workspace and select DEMO 101. **Weekly review**, choose a date in Alpha's week and include done work. Select Alpha, edit organization to Done, save, then **Review > Saved work > Alpha > Confirm date and representation**. **Sync** the update; repeat shows no change. | “The saved workspace survives restart. Weekly review shows the selected week, overdue work and a separate Needs dates list. I mark Alpha done, confirm the changed item and Sync. The event identity stays the same, its title shows Done and its managed reminder is removed. A local edit alone would not change Google.” |
| 4:35–5:05 | Run `uv run --locked --no-sync python scripts/check.py` on screen at the demonstrated commit. Show pytest executing and its actual final count, then the type-check result. | “These are the tests running on the demonstrated version. They exercise review rules, persistence, source changes and sync failures. The provider fakes make failure cases reproducible; they do not establish real notification delivery. The same checks and an installed-package OCR probe also run in CI.” |
| 5:05–5:50 | Show `eligible()` and the opening guard in `reminders()` in `syllabus_app/domain.py`; briefly show `test_only_confirmed_resolved_work_creates_or_updates` in `tests/test_sync_workflow.py`. End on the repository/report at the same commit. | “These checks keep draft or undated work out of outgoing events. The reminder guard returns no alarm for completed, ineligible or explicitly disabled work. They are pure rules, separate from network writes, so we can test them without a Google account. This test verifies that unconfirmed, undated and removed items cause no provider writes. I’m the sole member; code and documentation were Codex-assisted. The report identifies this version and its actual limitations.” |

Use actual menu labels when they include extra wording; item numbers depend on
the workspace. On this synthetic example, unrecognized wording can produce no
proposal: add or edit it manually rather than treating it as no coursework.
Keep source-validation details in the [report](../REPORT.md#validation-and-evidence);
do not claim the synthetic text demonstration itself ran all three original PDFs.

## Finish and explain the code

After recording, remove only these demo items through reviewed Sync, verify the
recorded events are gone, then repeat Sync. Preserve the workspace until cleanup
succeeds. Play the exported video from start to finish; verify it is **no longer
than 6:00**, includes the actual test run and code explanation, and has clear
audio and readable text. Put the video link directly in `REPORT.md`, check that
the instructor can open it from a BU account (for example, a suitably shared
Drive file or unlisted YouTube video), and fill in
[the delivery record](delivery.md#final-delivery-record).

Before submitting, be able to follow an item through these files and explain
the tests that protect each transition:

| Question | Read |
| --- | --- |
| Why was this a candidate, and where did its date come from? | [Input/OCR](../syllabus_calendar.py), [extraction](../syllabus_app/extraction.py), [reference labels](../tests/fixtures/README.md) |
| Why can this item be confirmed or sent? | [Domain records/rules](../syllabus_app/domain.py), [application actions](../syllabus_app/application.py) |
| What survives restart or an uncertain write? | [SQLite store](../syllabus_app/store.py), [sync coordinator](../syllabus_app/sync.py) |
| Where do credentials, conditional writes and notifications belong? | [OAuth](../syllabus_app/google_auth.py), [Google provider](../syllabus_app/google.py), [setup/limits](google-calendar.md) |
| How are menus and failures exercised? | [Terminal](../syllabus_app/terminal.py), [tests](../tests/), [rehearsal](../scripts/rehearse_demo.py) |
