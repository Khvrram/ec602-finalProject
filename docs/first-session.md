# First ten minutes

A practice run with no Google account and no syllabus. Nothing here can change a real
calendar. Install first ([prerequisites](installation.md#prerequisites)); the manual has the
[full workflows](../USER_MANUAL.md), and the [glossary](#glossary) below explains the terms.

Each step says what to do and what you should see. Wording is quoted from the app; your
course name and dates will differ. Menus are chosen with the arrow keys and Enter, and
**Esc** goes back one step. In `--plain` mode, type the menu number instead. Its main menu has fewer, differently
named entries: **Courses**, **Import / Add work** (import a file, paste, **Add manually**),
**Review / Organize / Needs dates** (**Import proposals** is the interactive **Review suggested work**; **Class meetings**
is here too), **Weekly review**, **Connections** (calendar), **Sync**, **Export ICS** and **Quit**. Plain mode's
**Sync** is the interactive **Sync changes**.

1. **Open practice mode.** From the project folder run
   `py setup_app.py --simulate` (Mac: `python3 setup_app.py --simulate`). Practice mode keeps its work in a
   `practice` folder inside your saved-work folder, apart from any real workspace; add `--data-dir "some folder"`
   only if you want it somewhere else.
   *Expect:* the installer's numbered steps (`Step 2 of 3 ...` and `Step 3 of 3 ...` on every run that is not
   `--launch`; `Step 1 of 3` only the first time), then `Practice mode: this workspace is <folder>\practice. It is
   separate from any real saved work.` Then a header line `SIMULATION: Sync changes a local test calendar only.
   No Google events or notifications are sent.` and the question **Connect or select Google now**. Answer **No**:
   `Skipped Google for now. Local work is available; connect later from Connections.`
2. **Create a course.** Choose **Create course**. Enter a name such as `DEMO 101`, term
   `Fall`, the year, and a time zone such as `America/New_York` (Enter accepts the
   suggestion), then save with Enter.
   *Expect:* `Course saved: DEMO 101 (Fall <year>) is now the selected course.` and a main menu
   titled `Main menu — DEMO 101`.
3. **Add one exam.** Choose **Add exam or special date**. The form's **Type** starts as **Exam**. Give a title
   such as `Midterm exam`, a date as `YYYY-MM-DD` (pick one in the future) and optionally a start time such as
   `15:00`, then **Save and confirm**. (In `--plain` mode the same step is **Import / Add work > Add manually**,
   which asks for the title, kind, date, start and end one at a time; its kind starts as `assignment`.)
   *Expect:* `Saved and confirmed Midterm exam locally. Sync changes will create it on the calendar.`
   (numbered mode: `Saved Midterm exam (confirmed). Sync changes will create it on the calendar.`).
   Leaving the date empty saves a draft instead ("Save without date").
4. **Pick the practice calendar and Sync.** Open **Google Calendar / connections** (heading
   `Simulation connection (no Google account)`), choose **Select writable test calendar**, then
   **Simulated primary calendar** and confirm. *Expect:* `Calendar selected: Simulated primary
   calendar (demo-student). Nothing was sent; choose Sync changes when ready.` Now choose
   **Sync changes**. *Expect* a preview like this (your dates differ):

   ```text
   SIMULATION ONLY — target: Simulated primary calendar, account demo-student, ID demo-student.primary, time zone America/New_York
     CREATE: Midterm exam (revision 1)
       [DEMO 101] Midterm exam
       Start: 2027-01-20T15:00:00-05:00 America/New_York
       End: 2027-01-20T15:15:00-05:00 America/New_York
       Color: Lavender
       Reminders: 1440 minutes before (popup)
       Visibility: Private; shown as Busy
       Importance: Not important
       Status: Not done
       Tags: none
       User supplied: Midterm exam; date 2027-01-20; time 15:00
       Point deadline; calendar display duration: 15 minutes
   TOTAL: 1 create for Simulated primary calendar (demo-student).
   ```

   The exam is shown as **Busy** (an assignment or deadline would say Free). With no end time the app shows a
   15-minute marker after the start. Approve it with **Send these changes** (Enter performs the highlighted
   action) and expect `Sync finished: 1 of 1 changes succeeded.` Run Sync again and expect `No approved changes.
   Needs dates, drafts, and unchanged items are not sent.`
5. **Quit and reopen.** Quit with **Ctrl+Q** (or the Quit entry); the app says saved work is
   ready for next time. Reopen with the same command plus `--launch`:
   `py setup_app.py --launch --simulate` (the same `--data-dir` too, if you used one).
   *Expect:* your course and exam are still there, and Sync still says `No approved changes`.

## Try an import (optional, 2 minutes)

Choose **Import a syllabus** (plain: **Import / Add work > PDF or UTF-8 text/Markdown**) and enter the path to
`examples/demo-syllabus.txt`.
*Expect:* `Source: demo-syllabus.txt, version 1. Read 1 page. 2 pending work suggestions
(1 with a date, 1 missing a date). Nothing was sent.` Open **Review suggested work** (plain: **Review > Import proposals**): the
first proposal highlights **Suggested — keep as a new draft** (Enter keeps it) with **Custom / fix**
second, and shows its evidence, for example `Found "Assignment Alpha due December 15, 2026 at 17:00."
on page 1 of demo-syllabus.txt.` The dated item stays a draft until you choose **Save and confirm**.

The example files use fixed December 2026 dates. If those dates have passed, the app still
accepts them. A confirmed past item is listed under Overdue in **Weekly review** and its Sync
preview adds `Note: this date is in the past; the event is created for the record and its
reminder cannot fire.` Edit the date in **My work / edit dates** for a realistic test.

Next: import a real syllabus (PDF or text) and compare each suggestion with the source.
When ready for Google, follow [Google setup](google-calendar.md). If anything differs from
the text above, see [troubleshooting](../USER_MANUAL.md#troubleshooting).

## Glossary

The names below are the ones the app's menus and messages use.

| Term | Meaning |
| --- | --- |
| **Course** | A class with a name, term, year, time zone, color and reminder defaults. Everything you add belongs to one course. |
| **Workspace** | The folder holding your saved courses, work and sync history (`--data-dir`; otherwise the default under your user folder). Practice mode (`--simulate`) uses its own `practice` folder inside it. |
| **Suggestion / proposal** | Work the app found in an imported source, listed under **Review suggested work**. Nothing is saved or sent until you keep, correct, merge or discard it. |
| **Evidence** | The sentence and page in the source a proposal came from (`Found "..." on page 2`). Hashes and the full text are under details. |
| **Draft** | Saved work you have not confirmed. Drafts are never sent to Google. |
| **Confirmed** (resolved) | Work with a date you approved, all-day or timed. Only confirmed, dated work can be synced. |
| **Needs review** | A dated draft: a date exists but you have not approved it yet. The item's own notes say if the app guessed the year, month/day order or a time-zone conversion. Check it, then **Save and confirm**. |
| **Needs dates** | Work with no date yet. It is kept, never overdue and never sent until you add a date. |
| **Reconfirm** | Editing confirmed work, or changing its course's time zone or reminder, returns it to draft; confirm it again before the next Sync. |
| **Custom / fix** | The choice below the highlighted **Suggested** one. It opens a form so you can edit instead of accepting as shown. |
| **Class meetings** | Weekly or dated class sessions, reviewed as a batch (semester dates, weekdays, exclusions) instead of one item at a time. |
| **Target calendar** | The Google calendar (and account) that Sync will write to. Check it in every preview. |
| **Sync preview** | The list of creates, updates and deletions Sync would perform, shown before anything is sent. Approving it applies exactly that list. |
| **Sync** | Applies the approved preview. It never imports Google's edits; if an event was changed or deleted in Google, **Review remote conflict** lets you decide. |
| **Mapping** | The app's record linking a saved item to its Google event, so edits update that event instead of making a duplicate. |
| **Busy / Free** | How an event shows on your calendar: class sessions and exams are Busy, deadlines Free. All events are Private. |
| **Removed work** | Work you removed. It leaves active lists, stays in **My work > Removed work**, and can be restored as a draft. |
| **IANA time zone** | A time zone written as `Area/City`, such as `America/New_York` or `Europe/London` (or exactly `UTC`). It knows each place's daylight-saving rules, which is why the app asks for it instead of `EST` or `US/Eastern`. |
| **ICS file** | A standard calendar file (`.ics`) that most calendar programs can import. **Export calendar file** writes one as a one-time snapshot; it does not link to Google, so use Sync for events you want kept up to date. |
| **ETag** | A version stamp Google attaches to each event. The app saves it when it sends an event and compares it before changing or deleting that event, so it can tell that someone edited the event in Google and ask you instead of overwriting. |
| **OCR** | Local text recognition for PDF pages that are only pictures. It runs on your computer and can take a while. |
