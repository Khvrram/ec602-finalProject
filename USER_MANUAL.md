# Syllabus to Calendar user manual

Use this Python terminal app to turn course documents and announcements into
reviewed deadlines and class sessions, organize your work, and send approved changes to Google
Calendar. You can start a course without a syllabus and keep work without dates.

**Start here:** [Install](docs/installation.md) · [Google connection](#connect-google-calendar)
· [First course](#create-a-course-and-add-work) · [Reminders](#reminders)
· [Troubleshooting](#troubleshooting).
Volunteers should follow the [Mac trial](docs/trial-macos.md) or
[Windows trial](docs/trial-windows.md), which also explains what results to return.

## Install and open

The supported targets are Windows 11 x64 and macOS 15+ on Apple Silicon or Intel.
From the extracted repository, run **`py setup_app.py` on Windows** or
**`python3 setup_app.py` on macOS**. An existing Python 3.9+ starts the installer;
it installs isolated tools, the app's Python 3.13 and locked dependencies. Follow
[installation](docs/installation.md#automatic-setup-recommended) for prerequisites
and Intel Mac build tools. The wizard guides Google connection/calendar selection
and course creation. Skip Google if credentials are not ready; connect later.

Reopen with the same command plus `--launch`, for example on Windows:

```text
py setup_app.py --launch
```

Saved work loads automatically. For a separate practice workspace (use `python3`
instead of `py` on macOS):

```text
py setup_app.py --simulate --data-dir "practice workspace"
```

Simulation uses a local test calendar; it cannot create Google events or deliver
notifications. Use a separate workspace for practice and real coursework.

## Moving through the menus

Type the number beside an action and press Enter. Enter accepts a value shown
in square brackets. Answer confirmation prompts with `yes` or `no`; `/back`
cancels the current step and preserves earlier saved work. Selecting **Quit**
exits the app. Most actions return to the main menu, so reopen **Review** when
you need another action on the same item.

| Main menu | What it does |
| --- | --- |
| 1. Courses | Create/select a course; change its color, time zone or defaults |
| 2. Import / Add work | Read a PDF/text file, paste an announcement or add manually |
| 3. Review / Organize / Needs dates | Keep/correct/merge proposals; organize, confirm or remove saved work |
| 4. Weekly review | Find dated, overdue, completed and undated work; edit from the view |
| 5. Connections | Sign into Google, choose a writable calendar or disconnect |
| 6. Sync | Preview and approve changes to the selected calendar |
| 7. Export ICS | Save a calendar-file snapshot |
| 8. Quit | Exit; previously saved work remains |

| Prompt | Enter |
| --- | --- |
| Date | `YYYY-MM-DD`, or `-` to keep it unknown |
| Start | 24-hour `HH:MM`, or `-` for all-day work when a date is known |
| End | Later `HH:MM` on the same day, or `-` for a point deadline |
| Time zone | An IANA name such as `America/New_York`; use the course's intended zone |
| Tags | Comma-separated words such as `reading, group`, or `-` to clear them |
| Reminder | `default`, `-1` for off, or an integer from `0` to `40320` minutes |

A point deadline has one due time; Google displays it for 15 minutes by default.
This display duration is shown during review and is editable under Courses.

## Create a course and add work

1. Choose **Courses > Create course (no syllabus required)**. Enter its name,
   term/year and time zone. Review the defaults and save.
2. Choose **Import / Add work**, then an input method:

   - **PDF or UTF-8 text/Markdown:** enter a local file path. Paths with spaces
     work; a surrounding pair of double quotes is accepted. PDFs use their text
     where available and local OCR where needed; OCR can take longer.
   - **Paste announcement:** paste the text, then enter `.` alone on a new line.
   - **Add manually:** enter a title, kind and date/time. Use date `-` for work
     that has not been scheduled. Manual items go straight to Saved work as drafts.

3. For imported/pasted items, open **Review > Import proposals**. Read the source
   context and warnings. Choose **Correct proposal before keeping or merging**
   if necessary, save, then reopen the proposal and **Keep as new draft**.
   Discard a false match or leave it pending if you cannot verify it yet.

Importing never sends events. A saved website PDF contains only captured pages,
not linked assignments. Relative dates, ambiguous dates and missing dates need
your decision. The extractor recognizes English work terms such as assignment,
exam, quiz, homework, report and project; other wording may require manual entry.
Zero proposals means no recognized work, not proof that the course has none.

## Review class meetings

After importing, choose **Review > Class meetings**, then the source. The app
prefers dated rows from a class schedule. If there is no dated class schedule,
it proposes weekly class/lecture times instead. Exams alone do not count as a
day-by-day class schedule. Office/student/TA hours are excluded by context.
Check the displayed source/page and OCR text yourself before accepting.

Recognized day forms include `every Tuesday, Thursday`, `T R`, `TR`, `T TR`,
`TuTh`, `TTh`, `Tue + Thu`, and `MWF`. **R means Thursday; TR means Tuesday and
Thursday.** The app shows full weekday names and lets you correct them.

1. Enter the inclusive semester start and end dates (at most 371 days).
2. Review source exclusions for no-class/exam rows. Enter additional holidays or
   cancellations as comma-separated `YYYY-MM-DD`, or `-` to explicitly confirm none.
   The app does not fetch a university holiday calendar.
3. Confirm the reminder (default **15 minutes** for classes), weekdays, start and
   end in 24-hour time. Missing or unclear times require your input. With multiple
   weekly patterns, choose which to include. Dated rows keep any explicit times;
   confirmed class times fill only missing times, and only listed dates are used.
4. Check **every date and time** in the compact preview and the shared course,
   time zone, color and reminder. Enter `details` to inspect full source evidence,
   then `yes` to save the batch locally. `/back` or `no` saves no sessions.
5. Choose **Sync**, check the calendar and events, then approve the send.

Classes use course colors, normal reminders, stable sync identities and ICS.
They appear in Saved work and the weekly view; past classes are not overdue deadlines.
Use **Discard a class schedule proposal** to reject an incorrect detection.
Edit/remove individual sessions
in **Saved work** when a class changes or is canceled, then confirm and Sync as usual.

Repeat imports do not duplicate generated meetings. On a changed source, dates
with an existing meeting (including a removed one) are shown as **RETAIN**; inspect
Saved work to correct them. A later source does not silently overwrite your edits
or remove old sessions. To add a second legitimate session on an existing date,
add it manually. Unrecognized layouts can be entered manually with kind `meeting`;
confirmation requires both start and end times. Reimport an older saved source
once to discover meetings after upgrading from a version without this feature.

## Organize and confirm

Choose **Review > Saved work**, select an item, then **Importance / tags / done /
reminder**. Importance, extra tags and completion are separate choices.
Colors belong to courses, not importance: change them under **Courses > Edit
selected course / color / defaults**. Automatic colors persist, but Google's
11-color palette can repeat across courses.

Reopen the item and choose **Confirm date and representation**. Check its date,
time zone, all-day/point-duration choice and reminder before saving. Only
confirmed, resolved items can create/update events. Editing an item or its course
settings returns affected work to review; confirm again before Sync.

An undated item stays in **Review > Needs dates**. It never becomes today's
deadline, overdue work or a reminder. To supply a date later, either edit that
saved item or import/paste the update and choose **Match to existing work**.
Select the same task, then **Accept proposed date/time; retain my title and
organization** and save the merge. Confirm the saved item afterward. A proposed
title match is a suggestion; you decide whether it is the same task.

Reimport an identical file into the same course to keep existing edits without
new proposals. A changed document produces proposals to review. A missing item
in a later document does not delete your saved work.

## Connect Google Calendar

An invited tester obtains the platform's Desktop client JSON from the project
owner and has their own Google account added to the test audience. You sign in
with your own account; you do not need the owner's Google password or tokens.
For your own installation/project, follow the [Cloud Console setup](docs/google-calendar.md#prepare-google-calendar).

Place the client file outside the repository:

| OS | Default location |
| --- | --- |
| Windows | `%LOCALAPPDATA%\SyllabusCalendar\credentials\google-desktop-windows.json` |
| macOS | `~/Library/Application Support/SyllabusCalendar/credentials/google-desktop-macos.json` |

1. Choose **Connections > Sign in or reconnect** and accept the default path,
   or enter the actual path to your client JSON.
2. Complete Google's browser sign-in with your account. Review and grant the
   requested calendar-list read and event read/write permissions.
3. Select your primary or another writable calendar, check the account/calendar
   shown, and approve. A separate calendar is optional.

Refresh credentials stay in Windows Credential Manager or macOS Keychain.
After restarting, **Use saved login / choose calendar** reuses your login.
If access expires or is revoked, use **Sign in or reconnect** again. Detailed
behavior and permission troubleshooting are in [Google setup](docs/google-calendar.md).

## Send, update and remove events

Choose **Sync**, read the destination and each create/update/delete, then approve
that preview. Sync includes eligible items across your courses, not just the
currently selected course. Open the returned Google event links and check them.
Repeating Sync without changes should propose no writes.

To update, edit the saved item, confirm it, and Sync again. To remove, choose
**Remove (preview calendar deletion later)** in the item's actions, then approve
its deletion through Sync. Only the selected target is changed. Switching to
another calendar preserves old mappings/events; it does not move earlier events.

Retry a failed operation through a new Sync preview. The app retains its pending
operation and identity. If Google was edited separately, inspect **Review remote
conflict**; accepting the reviewed remote version permits a later local overwrite,
not automatic import of Google's edits. Cancel if that is not what you intend.
Never solve a retry by repeatedly adding new copies of the same work.

**Disconnect and remove saved authorization** removes the saved login for that
client. It does not remove Google's events or reminders. Clean up unwanted events
through Sync before disconnecting. Other local workspaces using that client
share its saved login. Disconnect does not sign your browser out.

## Clear older calendar events

Use **Connections > Clear app events through date**, or run from the project folder:

```text
# Windows
py setup_app.py --launch --clear-through 2026-12-09
# macOS
python3 setup_app.py --launch --clear-through 2026-12-09
```

Replace the example date with your cutoff. For an installed command, use
`syllabus-calendar --clear-through YYYY-MM-DD`. Include your usual `--data-dir`
if you use a separate workspace; add `--simulate` only for a practice calendar.
Connect and select the intended calendar first.

The preview lists only this app's events whose **start date is on or before the
cutoff**, in the selected calendar's time zone. All-day dates stay date-only.
It can find app events from an older workspace too. Check the account, calendar,
dates and count, then type the exact `DELETE <calendar ID> THROUGH <date>` phrase.
Enter or `/back` cancels. Unrelated events and future starts are excluded; events
with guests, recurrence, changed ownership or conflicting versions are skipped
and reported. Successful deletions are checked by reading the event back.

Local work remains. Ordinary Sync will not recreate unchanged cleared items in
this workspace. To restore one deliberately, edit it, confirm it and Sync.
Other calendars and workspaces retain their own state.

If interrupted, rerun the command or open the same menu. Resume the saved cutoff,
or **Cancel remaining deletions** to verify earlier results without further
deletes. Resolve that saved clear before Sync on the same target. A skipped event
needs a fresh preview and confirmation. Deleting an event also removes its
scheduled reminders; this command has no automatic undo.

## Reminders

The app sets one Google reminder per item. Timed work defaults to 24 hours before
its start/deadline. All-day work defaults to 09:00 on the preceding day in the
course's zone. Overrides count minutes before the timed start or course-local
all-day midnight. Use `-1` to disable or `default` to restore the course rule.

For a first test, set a timed item at least ten minutes into the future with
reminder `1`. Confirm and Sync it while the reminder is still in the future.
Quit the terminal. In your browser, keep Google Calendar open and choose
**Settings > Notification settings > Alerts**. Desktop notifications also need
browser/OS permission; check Focus/Do Not Disturb if using them. Record whether
the event-specific notification actually arrives. Google explains the browser
requirements in [its notification help](https://support.google.com/calendar/answer/37242).

Google handles delivery; the terminal can be closed. Arrival depends on your
Calendar client and notification settings. A saved alarm setting alone does not
prove delivery. Marking work Done suppresses its reminder only after you confirm
and Sync the change; until then, the previously sent reminder remains active.

## Weekly planning and export

**Weekly review** accepts any date in the week and a display time zone. The week
runs Monday through Sunday. Include or hide done work; overdue is evaluated as
of now, even when viewing a different week. Needs dates and sync failures appear
separately. Choose to edit/complete work from the view, then confirm and Sync any
change you want reflected in Google.

**Export ICS** saves confirmed dated work across courses to a `.ics` file after
you approve the path. It is a snapshot, not a Google connection. Importers may
ignore colors/alarms or duplicate repeated imports. Use direct Google Sync for
managed updates; avoid importing a second copy of already synced work.

## Saved data and backups

Default workspaces are `%LOCALAPPDATA%\SyllabusCalendar` on Windows and
`~/Library/Application Support/SyllabusCalendar` on macOS. `--data-dir` selects
a different folder; reopen with that same option and folder to find your work.
Relative paths are resolved from the terminal's current folder.

Quit before copying your workspace as a backup. It contains coursework, source
evidence and sync mappings, so treat it as private. Credentials stay in the OS
credential store; a copied workspace may need sign-in on another computer.
Deleting a workspace does not delete events already sent to Google.

## Troubleshooting

| What happened | What to do |
| --- | --- |
| `git` or `uv` not found | Finish [installation](docs/installation.md), reopen the terminal, and check the commands again |
| Intel Mac dependency build fails | Use Python 3.13 and the Intel prerequisites; retain the error text for the owner |
| No proposals or no exact dates | Read the source; check Needs dates, add manually or paste later information |
| Could not read the PDF / OCR failed | Try another copy or UTF-8 text/manual entry; report the failure separately from zero deadlines |
| Client JSON missing/invalid | Confirm its full path and Desktop app format; invited testers ask the owner for the correct platform file |
| Google denies access | Confirm the account is invited and both permissions were granted; report school/admin restrictions to the owner |
| Sync sends nothing | Check confirmation, resolved date and selected target; unchanged items also produce no writes |
| Sync reports a conflict | Inspect the remote conflict and decide what to preserve before allowing any overwrite |
| No notification | Check the future reminder time, Sync result, open Calendar and client permissions; keep the missed result and retry |
| Saved work disappeared | Reopen the same `--data-dir` from the same folder; do not create a replacement database to fix a sync error |

When asking for help, send the action, exact error text, OS/Python version and
expected/actual result. Omit tokens, client JSON contents and unrelated calendar
details. Volunteers can use the [results form](docs/student-trial-results.md).
