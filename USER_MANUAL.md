# User manual

Import coursework, review it, then send approved deadlines and classes to Google
Calendar. A course can start without a syllabus or known dates. New to the app? Try the
[first ten minutes](docs/first-session.md); it also has a [glossary](docs/first-session.md#glossary)
for terms such as draft, Needs review, target calendar and Sync preview.

[Install](#install-and-open) · [Run](#run-after-installation) · [Add work](#create-a-course-and-add-work) ·
[Classes](#review-class-meetings) · [Remove syllabus](#remove-a-wrong-syllabus) · [Google](#connect-google-calendar) ·
[Sync](#send-update-and-remove-events) · [Help](#troubleshooting)

## Install and open

1. Download the [project ZIP](https://github.com/Khvrram/ec602-finalProject/archive/refs/heads/main.zip)
   and extract it.
2. Meet the [prerequisites](docs/installation.md#prerequisites) (computer, Python, internet).
3. Open PowerShell (Windows) or Terminal (macOS), then `cd "path to extracted folder"`.
   Use the folder containing `setup_app.py`.
4. With internet access, run your platform's command:

```text
# Windows
py setup_app.py
# macOS
python3 setup_app.py
```

Follow setup; choose **No** for Google if credentials aren't ready. Create and save
your first course to reach the main menu.
To try the app without Google, use [practice mode](#practice-without-google).

## Run after installation

Open PowerShell on Windows or Terminal on macOS in the project folder containing
`setup_app.py`. If needed, run `cd "path to your project folder"` first.

**Windows:**

```powershell
py setup_app.py --launch
```

**macOS:**

```sh
python3 setup_app.py --launch
```

These commands open the installed app and your saved work. If you used `--data-dir`
during setup, include the same path when reopening. For [practice](#practice-without-google), also include
`--simulate` (it opens the separate practice workspace, not your real one).

Use **↑/↓ and Enter** to choose, **Tab** to move between fields, and **Esc / Back**
to go back. **Esc steps back one prompt at a time**: in a chain of questions (creating or editing a
course, a manual item, a class review) it returns to the previous question with your answer still
filled in, and from the first question to the menu that opened it; an open dropdown closes first.
A field you empty on purpose (where its prompt says "clear the field") is blank, not the default.
Mouse selection works too. **Ctrl+F** searches a list (on short screens the
search box appears when you press it; the first Esc clears it). **Ctrl+S** or
**Ctrl+Enter** submits a form or pasted text; Enter on a form's last field also saves, and
you can always Tab to the **Import text** button and press Enter. Esc on a form or paste
box with typed text asks you to press Esc again before discarding it. Scroll the upper
panel for source details/results. **Ctrl+Q** quits and keeps saved work; an
operation already running finishes first (a file import can be cancelled with **Esc**, see below). Below 60 columns by 16 rows the app asks you
to enlarge the window; nothing is lost while you resize.

**Suggested** is highlighted first: Enter accepts it. Press ↓ for **Custom / fix**.
After you choose an action (Remove, Save, Discard, Mark done, Select calendar...), its
final confirmation has the action first and highlighted, so **Enter performs it**; the
other choice (**Keep**, **Don't save**, ...) or Esc leaves everything unchanged, and the
log always says what happened or that nothing was changed. The exceptions are
questions where the safe answer is no, so Enter does *not* do the risky thing: **Delete this course**,
**Remove everything from this course**,
saving a second copy of an existing item, restoring a class onto a day that already has one, including
**NOT SELECTED** app events in a calendar clear, sending cleared items again, writing an empty export file,
replacing an export file that already exists (**Keep existing file** is the default), and **Sync changes**
whenever the preview contains deletions. Clear's typed phrase is separate (see below).
Sync's preview is a full-height scrollable screen (↑/↓/PgUp/PgDn); the target, account and totals
stay pinned. Google writes always require a separate Sync approval. For older terminals or
numbered prompts, add `--plain` to your launch command.

## Create a course and add work

1. Use the course created during setup. **Courses / colors > Create course** adds another:
   enter its name, term/year and an IANA time zone such as `America/New_York` or `Europe/London` (`Area/City`
   spelling, or exactly `UTC`; `EST`, `US/Eastern`, `GMT` and `Etc/UTC` are refused, and the message suggests the
   right spelling when it can). Switch with
   **Courses / colors > Select course**; check the course shown at the top.
2. **Add exam or special date:** fill in the title, type (it starts as Exam), date and optional times,
   tags, importance and reminder. Choose **Save and confirm**, then **Sync changes**
   when ready. This also works for courses with no syllabus. Numbered mode's **Import / Add work > Add manually**
   asks only for the title, kind, date, start and end; add tags, importance, done or a reminder afterwards under
   **Review / Organize / Needs dates > Saved work >** the item **> Importance / tags / done / reminder**.
3. **Import a syllabus:** use **Browse** or enter the full PDF/text/Markdown filename.
   **Paste an announcement** accepts multiple lines; Ctrl+S or Ctrl+Enter imports them.
4. **Review suggested work:** select a proposal and inspect its source/date.
   Enter keeps it as a draft or accepts the shown merge; **Save and confirm** (offered for a
   valid dated proposal with no possible match) confirms it in one step. After each
   decision the next proposal is offered ("Proposal 2 of 3"; Esc stops), and the review ends with
   a summary and an offer to go to Sync. **Custom / fix** merges into a chosen saved item
   (only highlighted when exactly one saved item plausibly matches) or edits/saves a
   separate item (highlighted when nothing matches) in one form.
5. [Confirm dated drafts](#organize-and-confirm) before Sync. Review imported
   classes separately under **Class meetings**.

Dates use `YYYY-MM-DD` (month-first `12/18/2026` also works); times use 24-hour `HH:MM`. A blank date saves undated work.
Dates in the past are accepted: unfinished confirmed work shows as overdue, and the Sync preview notes that its
reminder cannot fire.
A blank start means all-day; a blank end displays a point deadline for 15 minutes
by default (never past midnight: a 23:59 deadline displays for one minute). An end time must be later on the same day.
All times use the shown course zone. Each field is checked where you type it: a Start or End that does not exist
or is ambiguous because of daylight saving (for example 02:30 on the spring-forward night), an End that is not later
than the Start, or an impossible date is refused with the reason, and you correct that field instead of losing the form.

Import sends nothing. PDFs use text or local OCR, which can take time: each scanned page is announced
(`Reading page 3 of 15 with OCR`; numbered mode prints `(scanned page, using OCR)`), the status line shows the
page, and **Esc** (Ctrl+C in plain mode) cancels between pages; a cancelled import saves nothing. The summary says how many pages were read (and
how many by OCR), how many suggestions have or lack a date, how many lines were skipped, and notes when
the text does not look like English. Each suggestion shows one sentence of evidence
(`Found "Homework 4 due Oct 7" on page 2`); hashes and the full source text are under details. Website
PDFs contain captured pages only.

How the app reads dates and times, so you know what to check:

- A slash date such as `10/7` is ambiguous. If the source has an unambiguous one (`9/25`) and nothing contradicts it,
  the others are read in that order, stay in Needs review, and carry the note `Month/day order inferred from 9/25 on
  page 1`. If the source shows both orders, or neither, nothing is inferred and you must settle it.
- A time followed by a zone (`2:00 PM PT`, `CET`, `UTC+02:00`, an IANA name) is converted to the course time zone
  with the note `Time converted from 14:00 PT to the course time zone`. An ambiguous abbreviation (`IST`, `BST`) or
  unknown zone keeps the time as written and warns; a zone on a class meeting line warns unless it is the course zone.
- A missing year is proposed from the course year, with a note, and never accepted silently. A two-digit year
  (`11/20/26`) within a year of the course year is read as that year; a four-digit year with an extra digit
  (`Sep 14, 20266`) is left unresolved.
- An offset from a stated date (`one week after Oct 5`, `2 weeks from Sep 1`, `3 days after ...`) is computed, stays in
  Needs review and carries a note such as `Computed from 'one week after Sep 14' (Sep 21, 2027)`.
- A due cue and a date without a work word the app knows (`Zorbulation due Oct 5`) becomes a proposal titled from the words
  before the cue, with the warning `The work type was not recognised; the title is the text before 'due'; check it`.
  A list such as `Exam dates: Oct 14, Nov 18, Dec 16.` becomes one Needs date proposal rather than being dropped.
- Lines that only illustrate (`Example:`, `e.g.`, `for instance`, `such as`) make no draft; the import summary counts
  them as skipped lines.

Extraction can still miss deadlines or misread misleading prose; compare against the source and add
missing work manually. Zero proposals does not mean zero coursework. Known limits that were deliberately left
(a weekday-only deadline such as `Submit Lab 3 report by Friday`, scrambled OCR lines, short headerless date lists)
are listed in [issue #168](https://github.com/Khvrram/ec602-finalProject/issues/168).

## Review class meetings

Open **Class meetings** and select the source. Previously reviewed or discarded
schedules remain available as **previously reviewed; review again**. Dated class schedules
take priority; labeled weekly class times are the fallback. Check that office
hours were excluded. **R = Thursday; TR or T TR = Tuesday/Thursday.**

1. Confirm inclusive semester dates (at most 371 days; the range is suggested from the dated rows).
2. Check source exclusions; enter extra holidays/cancellations as comma-separated
   `YYYY-MM-DD`, or `-` for none. University holidays are not fetched automatically.
   If a dated schedule skips a class day of the weekly pattern, the app adds it as `Class (Tue)` and says so in a
   "Check:" line naming some of those dates (`Check: 2 class day(s) on the weekly pattern have no row in the dated
   schedule (Sep 16, Sep 21) ...`); remove any that are holidays with the extra-cancellations step.
3. Confirm weekdays (weekly schedules only; dated rows carry their own dates), start/end times (asked only
   when a dated row has none) and then the reminder (default 15 minutes). Dated rows keep their explicit
   times. The app reports dated rows that fall outside your range or were excluded. If a class time does not
   exist on one date (a daylight-saving gap), it names that date and Enter skips just that date.
4. Check every generated date/time. **Show source details** opens evidence;
   **Save the shown sessions** confirms the batch. **Keep reviewing / cancel** or Esc cancels.
5. **Sync changes** sends the saved sessions after approval.

Use **Discard a class schedule proposal** for a false detection. Correct or remove
saved sessions individually. Alternate-week wording needs
manual correction (a warning marks it); weekday ranges such as `Mon-Fri` are understood; exclude skipped dates or add sessions manually. Past classes
are not overdue deadlines.

## Remove a wrong syllabus

1. Check the selected course, then open **Syllabi / remove imports**.
2. Select the wrong file and **Remove this syllabus and its work**.
3. Review the suggestions and saved items listed, then approve. Work shared with
   another source stays as a draft for you to check; other courses are unaffected.
4. If you sent those items to Google, approve their deletion in **Sync changes**.
   Repeat for each calendar you used. Then review the correct syllabus in **Class meetings**.

Removed work leaves the active list; its history remains under **My work > Removed work**.
The identical file will not repopulate dismissed suggestions when imported again.

Removed the wrong file? Open **Courses / colors > More course actions > Restore a
removed syllabus**, check the preview (suggestions and drafts that return, schedule
reopened), and approve. Work you removed yourself stays removed. The same menu can
**Remove everything from this course** (one step for a course that holds several
syllabi, class sessions, exams and deadlines: the preview counts them by kind, say "2
syllabi, 21 class sessions, 3 exams, ..." and how many are on your selected calendar. It
removes every syllabus, every saved item, including work you added yourself and work
shared between syllabi, your pending suggestions and open class schedules, whether or
not they were sent to Google. Enter keeps everything; the course itself stays, empty. If
any of it is on your calendar you are then offered **Delete their N events from the
calendar now**: Enter opens the normal Sync preview, which still needs your approval
before anything is deleted from Google, and **Not now** leaves them for the next Sync.
Each syllabus can be brought back with **Restore a removed syllabus**; work you added
yourself returns from **My work > Removed work**),
**Delete this course** (preview first; Enter keeps the course, you must choose
Delete; Google events are deleted only after you approve them in Sync changes),
**Restore a deleted course** (Enter restores it: the work the deletion removed returns as
drafts, its suggestions and class schedules reopen, and work you had removed earlier stays
removed), **Re-confirm work** returned to review by a time zone or reminder change, and
**Repair a course whose time zone cannot be read** (the course was hidden because its saved
time zone is not valid; choose it, enter the right zone, and only the zone is replaced).

## Organize and confirm

1. Open **My work / edit dates** and select an item. Check its date, time zone,
   reminder and source in the upper panel.
2. For a correct dated draft, Enter accepts **Suggested — confirm**. To change
   anything, choose **Custom / fix**, edit the form, then **Save and confirm**.
   Tags are comma-separated; blank clears them. Invalid entries stay in the form.
3. Use **Mark done / Mark not done** for completion, then approve the local change.
   Completion never changes whether work is reviewed: a draft stays a draft and confirmed
   work stays confirmed (this is the same in numbered mode).
   [Sync](#send-update-and-remove-events) sends confirmed changes to Google.

Change course colors under **Courses / colors > Edit selected course / color / defaults**;
save. A color or name change updates events at the next Sync; a time zone or reminder change returns affected work to draft, and **Courses > More course actions > Re-confirm work** approves it again. Colors represent courses; importance and
completion are separate.

Undated work appears in My work and Weekly review's **Needs dates**, without
becoming overdue or generating reminders. Add its date through **Custom / fix**,
or import a later announcement and review its proposed merge. A suggested merge
keeps saved dates, fills a previously unknown date and stays a draft for confirmation.
Ambiguous matches stay pending until you choose; they never merge automatically.

## Connect Google Calendar

Follow [Google setup](docs/google-calendar.md) to obtain and store a Desktop client
JSON. Invited testers get it privately from the owner and sign in with their own account.

Choose **Google Calendar / connections > Sign in or reconnect**. Use **Browse** or
enter the full JSON filename, not just the folder. Enter accepts the displayed path.
Finish browser consent, then return to the terminal. Select a writable calendar
(read-only calendars are disabled) and approve **Select this target**. Your primary calendar is supported. If setup already
connected the intended calendar, continue to Sync.
After restarting, **Use saved login / choose calendar** reuses authorization.

## Send, update and remove events

With Google connected, choose **Sync changes** from the home screen. It previews changes
across all courses for the selected calendar. Drafts and undated work are not sent.
Check the account, calendar and each create/update/delete, then approve.
Open the returned Google links to verify results. Repeating Sync without changes
should produce no writes.

Each Sync first checks the calendar with one request for events you deleted or edited
in Google. They are listed and appear under sync failures; open **Review remote conflict**
to recreate a deleted event (with a new ID) or to accept Google's version. Nothing is
overwritten without that review; details this app does not manage (a location you add in Google)
do not count as an edit, and an edit you undo clears at the next check. The preview does not
list a change to an event with an open conflict. If another window is saving while Sync runs,
Sync stops and says how many changes were already sent; run Sync again to finish. The preview also states each event's visibility:
events are always **Private**; class sessions and exams show as **Busy**, deadlines as **Free**.
Results say what happened: created, updated or deleted. "Cancelled" or "reconciled"
means nothing new was sent; run Sync again.

- **Update:** edit the saved item, **Save and confirm**, then Sync.
- **Delete:** in My work, choose **Remove this item**, approve locally, then approve deletion in Sync.
- **Restore:** open **My work > Removed work**, select the item, restore as a draft, then confirm and Sync.
- **Retry:** run Sync again. For a remote conflict, inspect **Review remote conflict**
  before allowing a local overwrite; it does not import Google's edits.

Switching calendars preserves earlier events and mappings; it does not move them.
Disconnect removes saved authorization, not Google events or reminders, and says whether a
saved login was found; it works even if you moved the credentials file. Clean up
unwanted events through Sync before disconnecting or discarding a workspace.
Sign-in prints its web address if the browser does not open, waits two and a half
minutes, then offers **Try again**.

## Clear older calendar events

Choose **Google Calendar / connections > Clear app events through date**. It previews only app-created
events whose **start date is on or before the cutoff**, in the selected calendar's
time zone. This can include app events from older workspaces.

Check the account, calendar and event list. Type the exact
`DELETE <calendar ID> THROUGH <date>` phrase to enable **Delete events**. Choose
**Back** or Esc to cancel; blank Enter cannot delete anything.
Unrelated/future events are excluded. Protected or changed events are skipped and
reported. Deletions are verified and have no automatic undo.
Only events this workspace sent are selected. Copies, events from another computer or
workspace, and events with no local record are listed as **NOT SELECTED**; including
them is a separate question that defaults to No. Pending Sync operations are reported before you type anything.
No option skips the typed phrase, though the exact phrase may be piped in.

Local work remains; unchanged cleared items are not resent on their own. **Sync** tells you how many
confirmed items were cleared and offers **Send cleared items again**; choose it to see them in the
normal preview and approve as usual (or edit and confirm one item). After interruption, reopen this command to
resume or cancel remaining deletions before using Sync on that target.

## Reminders

| Item | Default reminder |
| --- | --- |
| Timed work | 24 hours before |
| All-day work | 09:00 on the preceding day in the course time zone |
| Class session | 15 minutes before |

Use `default`, `-1` for off, or `0`–`40320` minutes (Google's limit). **Done cancels reminders only
after confirmation and Sync**; until then the previous Google alarm remains active.

To test delivery, set a timed item at least ten minutes ahead with reminder `1`.
Confirm and Sync before the alarm time, then quit the terminal. Keep Google Calendar
open with **Settings > Notification settings > Alerts**. Check browser/OS permissions
and Focus/Do Not Disturb when using desktop/mobile notifications. Record actual
receipt or a missed attempt; saved alarm settings alone do not prove delivery.
[Google notification help](https://support.google.com/calendar/answer/37242).

## Weekly planning and export

**Weekly review** shows Monday–Sunday for the chosen date/time zone, with done work
optional. Overdue lists unfinished confirmed assignments, group work and exams once their end has passed; classes, special dates and drafts are never overdue. Needs review (dated drafts), Needs dates and sync problems (including events whose work is now a draft) are separate.
Edit from this view, then confirm and Sync changes intended for Google.

**Export calendar file:** enter an output path ending in `.ics` and approve saving.
For example, `calendar.ics` saves in the project folder. When more than one course has confirmed dated work you choose all courses or one, with event counts shown.
It includes confirmed dated work with its time zone as a snapshot; importers may ignore colors/alarms or
duplicate repeated imports. Prefer direct Sync for managed updates.

## Troubleshooting

| Problem | Next step |
| --- | --- |
| `py` is not recognized, "Python was not found; run without arguments to install from the Microsoft Store", or `setup_app.py` not found | Python is missing, or only Windows' Store shortcut is installed. Fixes (including using `python` instead of `py`) are in [installation problems](docs/installation.md#installation-problems). For "not found", open the extracted folder that contains `setup_app.py` |
| "Setup stopped: ... failed (exit code N)" followed by a list of common causes | Network, proxy or campus firewall, antivirus/SmartScreen, disk space, a long folder path or (Intel Mac) missing [build tools](docs/installation.md#additional-intel-mac-prerequisites). Match your cause in [installation problems](docs/installation.md#installation-problems), then rerun the same command; saved work is kept |
| Interface unavailable or missing dependencies after updating | Rerun setup once; use `--launch --plain` for numbered prompts |
| Credentials path rejected | Include the `.json` filename or use Browse; a folder alone is not a client file |
| PDF unreadable / OCR fails | Try another copy or text/manual entry; distinguish failure from zero proposals |
| Missing or wrong proposals | Compare with the source; correct, add manually or paste later information |
| Class times disappeared after review/discard | Open Class meetings and select the previously reviewed source |
| Wrong syllabus still suggests exams | Use Syllabi / remove imports; deleting saved items alone does not discard pending suggestions |
| Google denies access | Check the Desktop JSON, invited account, both permissions and school/admin restrictions |
| Google shows "Google hasn't verified this app" | Expected while the project is in Testing: choose **Continue** (or **Advanced**, then go to the app); see [what you will see](docs/google-calendar.md#what-you-will-see) |
| Google says "Access blocked: ... has not completed the Google verification process" (Error 403: access_denied) | Your account is not a listed test user. Ask the owner to add it ([setup](docs/google-calendar.md#what-you-will-see)) |
| Sign-in page never opens, or "timed out" after two and a half minutes | The app prints the web address; paste it into a browser, finish consent, then return. After the timeout choose **Try again** |
| Reconnect message about once a week | Testing-mode login tokens expire after about 7 days; sign in again ([why and how](docs/google-calendar.md#when-sign-in-stops-working)) |
| "Please enlarge the window: this screen needs at least 60 columns by 16 rows" | The terminal is too small. Enlarge or maximize it; nothing is lost while you resize. Or reopen with `--plain` for numbered prompts |
| Ctrl+Enter does nothing | Some terminals never send it. Use **Ctrl+S**, or Tab to the **Import text** button and press Enter. In `--plain` mode a line containing only `.` ends pasted text |
| Esc did not go back, or asks to press it again | Esc steps back one question and keeps your answers. On a form or paste box with typed text, the first Esc only warns "Press Esc again"; an open dropdown or a search box closes first. In `--plain` mode type `/back` |
| Enter does nothing at a numbered menu (`--plain`) | Numbered menus have no default: type the number (the app says "Choose a number from 1 to N"). Yes/no questions show their default in brackets, and Enter accepts it |
| Sync says "No approved changes" | Nothing needs sending: drafts, Needs dates and unchanged work are never written. The next line, "Not sent until you review and confirm them: …", counts what is waiting and names the screen to review it in. Check the work is confirmed, has a date and the selected target is the one you meant |
| Sync conflicts | Review the remote event before authorizing overwrite |
| No notification | Check future alarm time, Sync result and client settings; retain the missed result |
| Saved work missing | Reopen the same `--data-dir`; relative paths depend on the terminal's folder. Practice (`--simulate`) work lives in its own `practice` folder and does not appear in a normal launch, nor the reverse |
| After updating, Sync lists UPDATE for events you did not change | Expected once after an upgrade: the event description is written in a newer format. Read the preview and approve it: these are updates to events already in Google, and a second Sync lists nothing |
| A message names a course whose time zone was changed (for example `EST` to `America/Panama`), or says a course could not be read | See [Updating an existing workspace](#updating-an-existing-workspace) |

For help, send the action, exact error, OS/Python version and expected/actual result,
plus the last lines of `app.log` in your data folder (see **Saved data and backups**).
It holds only error types, HTTP codes and Google error codes, never tokens or event text.
Exclude credentials and unrelated calendar content. Volunteers use the
[trial guides](docs/student-trial.md) and [results form](docs/student-trial-results.md).

## Reference (optional)

### Practice without Google

From the project folder, run your platform's command:

```text
# Windows
py setup_app.py --simulate
# macOS
python3 setup_app.py --simulate
```

Skip connection during setup, then create a practice course. Before Sync, use
**Google Calendar / connections > Select writable test calendar** and approve a writable target.
Practice never sends Google events or notifications. To reopen, add `--launch`
to the same command (`py setup_app.py --launch --simulate`). Without `--data-dir`, `--simulate` uses a `practice`
folder inside your default saved-work folder and prints `Practice mode: this workspace is <folder>`; it never opens
your real workspace, and deleting the saved-work folder removes it too. Add `--data-dir "some folder"` only to keep
practice somewhere else (keep it on every reopen). Practice results say "in the practice calendar" instead of "in Google".

<details>
<summary>Numbered / plain mode</summary>

Add `--plain` to setup or launch. Piped input/output automatically uses this mode.
Type a menu number, then Enter; Enter accepts bracketed defaults. Ending the input (the end of piped
input, Ctrl+D on a Mac, Ctrl+Z then Enter on Windows) at the main menu exits with code 0; ending it in the middle of an action, such as a form, exits with code 1
and discards what was not submitted; Ctrl+C exits with code 130. Each prints what happened first (`Input ended; unsubmitted
edits were cancelled.` or `Interrupted; ...`), and saved work is never affected. `/back` steps back one question in a chain
(and from the first question to the menu that opened it); type `-` where a prompt says it leaves a field out. Confirmations after an
action you chose default to performing it (`[yes]`); answer `y`/`yes` or `n`/`no` in any case, or
`/back` to cancel. The no-by-default questions listed above show `[no]`. Pasted text ends with `.` on a
line by itself (type `..` for a pasted line that is just a dot); leading spaces are kept.
Piped output is UTF-8, so titles with symbols print instead of crashing.

Plain menu equivalents: **Import / Add work** imports/pastes/adds manually (**Add manually** is the
interactive **Add exam or special date**, with fewer questions; see [Create a course and add work](#create-a-course-and-add-work));
**Review / Organize / Needs dates** reviews proposals (**Import proposals**), saved work, Needs dates, removed work and
**Class meetings**; **Weekly review**, **Connections**, **Sync** and **Export ICS** perform the corresponding home actions.
Use **Courses > Syllabi / remove imports** to remove a wrong source.
Both modes follow the same state rules: a dated manual entry or edit is saved
**and confirmed** in one step (you are asked to confirm it), an undated one stays a draft, and
completion/organization changes keep the review state. Differences: numbered mode asks
questions one at a time instead of showing one form, and proposals are reviewed one at a time
(its **Correct proposal** edits the pending proposal without saving it as work).

</details>

<details>
<summary>Course defaults and other weekday forms</summary>

Point deadlines display for 15 minutes by default; change this under Courses.
Google's 11 course colors may repeat. All-day reminder overrides count backward
from course-local midnight. Other weekday forms include `TuTh`, `TTh`,
`Tue + Thu` and `MWF`.

</details>

<details>
<summary>Repeat imports, changed sources and class conflicts</summary>

Identical imports preserve edits without new proposals. Changed sources need
review and never delete missing work. Class dates with existing sessions,
including removed ones, are marked **RETAIN**. Correct these in My work;
add a legitimate second same-day session manually with kind `meeting` and both
start/end times. Classes belonging only to a removed syllabus do not block its
replacement. Reimport an older source once after upgrading from a version
without class extraction.

</details>

<details>
<summary>Clear from the command line</summary>

```text
# Windows
py setup_app.py --launch --clear-through 2026-12-09
# macOS
python3 setup_app.py --launch --clear-through 2026-12-09
```

Replace the cutoff and include your usual `--data-dir`; use `--simulate` only for
practice. Connect/select the calendar first. The installed entry point also
accepts `syllabus-calendar --clear-through YYYY-MM-DD`.

Clear skips guests, recurring events, changed ownership and version conflicts.
Skipped events need a fresh preview. Other workspaces retain their own sync state.

</details>

### Updating an existing workspace

Opening saved work with a newer version upgrades it once and copies the old database aside first
(`work.sqlite3.v4.bak`, named for the version it came from, in the same folder). Keep that copy until you have
checked your work.

- **Time zones.** Older versions accepted spellings such as `US/Eastern`, `EST` or `Etc/GMT+5`. The upgrade rewrites
  them to the IANA name (`US/Eastern` to `America/New_York`). A fixed offset has no daylight saving, so it
  maps to a zone with the same offset all year (`EST` to `America/Panama`) so events already in Google keep their times, and the
  app prints `Check: <course>: Time zone EST is a fixed offset ...` at start-up and in the week view. If you meant a daylight-saving
  zone, change it under **Courses / colors > Edit selected course** and re-confirm the work it returns to draft.
- **A course that still cannot be read** (its saved zone is not a real zone) is hidden together with its work,
  and the message says so. **Courses / colors > More course actions > Repair a course whose time zone cannot be read**
  replaces only the zone; the course's work, syllabi and Google links are kept. **Clear app events** can still remove its Google events.
- **Event descriptions.** The description text of synced events was reformatted, so the first Sync after an
  upgrade can list a one-time **UPDATE** for events that are already in Google although you changed nothing. This is
  expected. Read the preview, approve it, and the next Sync lists nothing.

<details>
<summary>Saved data and backups</summary>

Default workspaces: `%LOCALAPPDATA%\SyllabusCalendar` on Windows and
`~/Library/Application Support/SyllabusCalendar` on macOS. `--data-dir` overrides this.
Quit before copying a workspace; it contains private coursework, evidence and sync
mappings. Deleting it does not delete Google events. Practice mode's `practice` folder is inside the
default folder, so deleting the default folder removes both.

The diagnostic log `app.log` (with two older rotated copies) is in the same folder.
Your Google login is kept outside the workspace, in the operating system's credential store
([where, and what disconnecting does](docs/google-calendar.md#where-your-login-is-stored)). A backup
moved to another computer may need sign-in. To remove the app, its saved login and its folders, follow
[Uninstall](docs/installation.md#uninstall).

</details>
