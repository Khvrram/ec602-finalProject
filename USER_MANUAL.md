# User manual

Import coursework, review it, then send approved deadlines and classes to Google
Calendar. A course can start without a syllabus or known dates.

[Install](#install-and-open) · [Run](#run-after-installation) · [Add work](#create-a-course-and-add-work) ·
[Classes](#review-class-meetings) · [Google](#connect-google-calendar) ·
[Sync](#send-update-and-remove-events) · [Help](#troubleshooting)

## Install and open

1. Download the [project ZIP](https://github.com/Khvrram/ec602-finalProject/archive/refs/heads/main.zip)
   and extract it.
2. Check the [installation prerequisites](docs/installation.md#automatic-setup-recommended):
   Windows 11 x64 or macOS 15+, Python 3.9+, and additional build tools for Intel Macs.
3. Open PowerShell (Windows) or Terminal (macOS), then `cd "path to extracted folder"`.
   Use the folder containing `setup_app.py`.
4. With internet access, run your platform's command:

```text
# Windows
py setup_app.py
# macOS
python3 setup_app.py
```

Follow setup; skip Google with `no` if credentials aren't ready. Create and save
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
during setup, include the same path when reopening; for practice, also include
`--simulate`.

Type a menu number and press Enter. Enter accepts the bracketed default; type
`yes` when asked to save or approve. `/back` cancels the current step. **Quit**
closes the app; saved work remains. Most actions return to the main menu.
**Review** below means **Review / Organize / Needs dates** on that menu.

## Create a course and add work

1. Use the course created during setup. **Courses > Create course** adds another:
   enter its name, term/year and a time zone such as `America/New_York`. Switch with
   **Courses > Select course**; check the main-menu heading.
2. **Import / Add work:** choose **PDF or UTF-8 text/Markdown** and enter a full file
   path, **Paste announcement** (end with `.` alone), or **Add manually** and save.
   File paths accept spaces and surrounding double quotes.
3. **Review > Import proposals:** inspect each item and choose **Keep as new draft**,
   correct, discard or leave pending. After correcting, reopen the proposal to keep it.
   Kept proposals and manual drafts appear in **Review > Saved work**.
4. [Confirm each dated draft](#organize-and-confirm) before Sync. Undated work stays
   in **Needs dates** until you supply a date.

For manual dates/times, use `YYYY-MM-DD` and 24-hour `HH:MM`. At **Date**, `-` means
unknown; at **Start**, all-day; at **End**, a point deadline. An end time must be
later on the same day.

Import sends nothing. PDFs use text or local OCR, which can take time. Website
PDFs contain captured pages only. Extraction can miss wrapped/relative deadlines
or misread time zones and misleading prose; compare against the source and add
missing work manually. Zero proposals does not mean zero coursework.
[Known limits](https://github.com/Khvrram/ec602-finalProject/issues/40).

## Review class meetings

Open **Review > Class meetings** and select the source. Dated class schedules
take priority; labeled weekly class times are the fallback. Check that office
hours were excluded. **R = Thursday; TR or T TR = Tuesday/Thursday.**

1. Confirm inclusive semester dates (at most 371 days).
2. Check source exclusions; enter extra holidays/cancellations as comma-separated
   `YYYY-MM-DD`, or `-` for none. University holidays are not fetched automatically.
3. Confirm weekdays, start/end times and the reminder (default 15 minutes).
   Dated rows keep their explicit times; your defaults fill missing times.
4. Check every generated date/time. Enter `details` for source evidence, then
   `yes` to save. `no` or `/back` cancels the batch.
5. **Sync** to send the saved sessions.

Use **Discard a class schedule proposal** for a false detection. Correct or remove
saved sessions individually. Alternate-week and weekday-range wording needs
manual correction; exclude skipped dates or add sessions manually. Past classes
are not overdue deadlines.

## Organize and confirm

1. Open **Review > Saved work** and select an item. Use **Edit title/date/time/kind**
   to correct it, or **Importance / tags / done / reminder** to organize it; save changes.
   Tags are comma-separated; `-` clears them.
2. Reopen the item and choose **Confirm date and representation**. Check the date,
   time zone, all-day or timed representation, and reminder; answer `yes` to **Save
   this change**. Its status becomes `confirmed`.
3. Repeat for each dated draft, then [Sync](#send-update-and-remove-events).
   Edits require confirmation again.

Change course colors under **Courses > Edit selected course / color / defaults**;
save, then reconfirm affected work. Colors represent courses; importance and
completion are separate.

Undated work stays in **Needs dates** without becoming overdue or generating
reminders. Edit the saved item when a date arrives, or import the update and
**Match to existing work > Accept proposed date/time; retain my title and
organization**. Confirm afterward; a title match is only a suggestion.

## Connect Google Calendar

Follow [Google setup](docs/google-calendar.md) to obtain and store a Desktop client
JSON. Invited testers get it privately from the owner and sign in with their own account.

Choose **Connections > Sign in or reconnect**, enter the file path, finish browser
consent, then return to the terminal. Select a writable calendar and answer `yes`
to **Select this target**. Your primary calendar is supported. If setup already
connected the intended calendar, continue to Sync.
After restarting, **Use saved login / choose calendar** reuses authorization.

## Send, update and remove events

With Google connected, choose **Sync** from the main menu. It previews changes
across all courses for the selected calendar. Drafts and undated work are not sent.
Check the account, calendar and each create/update/delete, then approve.
Open the returned Google links to verify results. Repeating Sync without changes
should produce no writes.

- **Update:** edit the saved item, confirm, then Sync.
- **Delete:** choose **Remove (preview calendar deletion later)**, then approve deletion in Sync.
- **Retry:** run Sync again. For a remote conflict, inspect **Review remote conflict**
  before allowing a local overwrite; it does not import Google's edits.

Switching calendars preserves earlier events and mappings; it does not move them.
Disconnect removes saved authorization, not Google events or reminders. Clean up
unwanted events through Sync before disconnecting or discarding a workspace.

## Clear older calendar events

Choose **Connections > Clear app events through date**. It previews only app-created
events whose **start date is on or before the cutoff**, in the selected calendar's
time zone. This can include app events from older workspaces.

Check the account, calendar and event list. Type the exact
`DELETE <calendar ID> THROUGH <date>` phrase to delete; Enter or `/back` cancels.
Unrelated/future events are excluded. Protected or changed events are skipped and
reported. Deletions are verified and have no automatic undo.

Local work remains; unchanged cleared items are not resent by this workspace.
To restore one, edit, confirm and Sync. After interruption, reopen this command to
resume or cancel remaining deletions before using Sync on that target.

## Reminders

| Item | Default reminder |
| --- | --- |
| Timed work | 24 hours before |
| All-day work | 09:00 on the preceding day in the course time zone |
| Class session | 15 minutes before |

Use `default`, `-1` for off, or `0`–`40320` minutes. **Done cancels reminders only
after confirmation and Sync**; until then the previous Google alarm remains active.

To test delivery, set a timed item at least ten minutes ahead with reminder `1`.
Confirm and Sync before the alarm time, then quit the terminal. Keep Google Calendar
open with **Settings > Notification settings > Alerts**. Check browser/OS permissions
and Focus/Do Not Disturb when using desktop/mobile notifications. Record actual
receipt or a missed attempt; saved alarm settings alone do not prove delivery.
[Google notification help](https://support.google.com/calendar/answer/37242).

## Weekly planning and export

**Weekly review** shows Monday–Sunday for the chosen date/time zone, with done work
optional. Overdue is evaluated as of now. Needs dates and sync failures are separate.
Edit from this view, then confirm and Sync changes intended for Google.

**Export ICS:** enter an output path ending in `.ics` and approve saving.
For example, `calendar.ics` saves in the project folder. It includes confirmed
dated work across courses as a snapshot; importers may ignore colors/alarms or
duplicate repeated imports. Prefer direct Sync for managed updates.

## Troubleshooting

| Problem | Next step |
| --- | --- |
| `py` / `python3` unavailable, or setup file not found | Check [prerequisites](docs/installation.md) and open the extracted folder containing `setup_app.py` |
| Installation or Intel Mac build fails | Check [prerequisites](docs/installation.md), retain the error, then rerun setup |
| PDF unreadable / OCR fails | Try another copy or text/manual entry; distinguish failure from zero proposals |
| Missing or wrong proposals | Compare with the source; correct, add manually or paste later information |
| Google denies access | Check the Desktop JSON, invited account, both permissions and school/admin restrictions |
| Sync does nothing | Check resolved dates, confirmation and selected target; unchanged work needs no write |
| Sync conflicts | Review the remote event before authorizing overwrite |
| No notification | Check future alarm time, Sync result and client settings; retain the missed result |
| Saved work missing | Reopen the same `--data-dir`; relative paths depend on the terminal's folder |

For help, send the action, exact error, OS/Python version and expected/actual result.
Exclude credentials and unrelated calendar content. Volunteers use the
[trial guides](docs/student-trial.md) and [results form](docs/student-trial-results.md).

## Reference (optional)

### Practice without Google

From the project folder, run your platform's command:

```text
# Windows
py setup_app.py --simulate --data-dir "practice workspace"
# macOS
python3 setup_app.py --simulate --data-dir "practice workspace"
```

Skip connection during setup, then create a practice course. Before Sync, use
**Connections > Select writable test calendar** and approve a writable target.
Practice never sends Google events or notifications. To reopen, add `--launch`
to the same command, keeping `--simulate` and the same `--data-dir`.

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
including removed ones, are marked **RETAIN**. Correct these in Saved work;
add a legitimate second same-day session manually with kind `meeting` and both
start/end times. Reimport an older source once after upgrading from a version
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

<details>
<summary>Saved data and backups</summary>

Default workspaces: `%LOCALAPPDATA%\SyllabusCalendar` on Windows and
`~/Library/Application Support/SyllabusCalendar` on macOS. `--data-dir` overrides this.
Quit before copying a workspace; it contains private coursework, evidence and sync
mappings. Deleting it does not delete Google events.

Authorization stays in Windows Credential Manager or macOS Keychain. Workspaces
using the same client share that login; disconnecting affects them too, but does
not sign your browser out. A backup moved to another computer may need sign-in.

</details>
