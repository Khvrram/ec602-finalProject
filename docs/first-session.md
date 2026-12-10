# First ten minutes

A practice run with no Google account and no syllabus. Nothing here can change a real
calendar. Install first ([installation](installation.md)); the manual has the
[full workflows](../USER_MANUAL.md).

1. **Open practice mode.** From the project folder run
   `py setup_app.py --simulate --data-dir "practice workspace"` (Mac: `python3 ...`).
   Expect the installer's three numbered steps the first time, then a wizard. Answer
   **No** when asked about Google.
2. **Create a course.** Enter a name such as `DEMO 101`, term `Fall`, the year and a
   time zone such as `America/New_York`, then save. Expect a main menu headed
   by your course name, and a banner saying that a simulated calendar is in use.
3. **Add one deadline.** Choose **Add exam or special date**, give a title, a date as
   `YYYY-MM-DD` and optionally a start time such as `15:00`, then **Save and confirm**.
   Expect the item to appear under your saved work as confirmed.
4. **Pick the practice calendar and Sync.** Open **Google Calendar / connections**,
   choose **Select writable test calendar**, approve it, then choose **Sync changes**.
   Expect a preview listing one new event for the practice calendar; approve it and
   expect a success line. Run Sync again and expect **no changes**.
5. **Quit and reopen.** Quit (Ctrl+Q, or the Quit entry). Reopen with the same command
   plus `--launch`: `py setup_app.py --launch --simulate --data-dir "practice workspace"`.
   Expect your course and deadline to be there.

Next: import a real syllabus (PDF or text) and compare each suggestion with the source.
When ready for Google, follow [Google setup](google-calendar.md).

## Glossary

| Term | Meaning |
| --- | --- |
| **Course** | A class with a name, term, year, time zone, color and reminder defaults. Everything you add belongs to one course. |
| **Workspace** | The folder holding your saved courses, work and sync history (`--data-dir`; otherwise the default under your user folder). |
| **Suggestion / proposal** | Work the app found in an imported source. Nothing is saved or sent until you keep, correct, merge or discard it. |
| **Draft** | Saved work you have not confirmed. Drafts are never sent to Google. |
| **Confirm** (resolved) | Approving a date and its all-day or timed form. Only confirmed, dated work can be synced. |
| **Reconfirm** | Editing confirmed work, or changing its course's color, returns it to draft; confirm it again before the next Sync. |
| **Needs dates** | Work with no date yet. It is kept, never overdue and never sent until you add a date. |
| **Custom / fix** | The choice below the highlighted **Suggested** one. It opens a form so you can edit instead of accepting as shown. |
| **Target** | The Google calendar (and account) that Sync will write to. Check it in every preview. |
| **Sync** | Previews, then applies, exactly the creates, updates and deletions you approve. It never imports Google's edits. |
| **Mapping** | The app's record linking a saved item to its Google event, so edits update that event instead of making a duplicate. |
| **OCR** | Local text recognition for PDF pages that are only pictures. It runs on your computer and can take a while. |
