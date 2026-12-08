# Outside-student trial

This is a ready-to-run protocol for
[#8](https://github.com/Khvrram/ec602-finalProject/issues/8), **not a completed
study**. Recruit one student who did not implement the app. Allow about 45 minutes,
including installation and a reminder wait. Prepare/rehearse the handoff now;
run the formal acceptance trial after #7, as recorded in the ticket dependency.

## Prepare the handoff

Give the student the exact reviewed commit/PR, [installation instructions](installation.md),
[Google setup](google-calendar.md), and [the feedback form](student-trial-results.md).
Ask them to use their own writable Google calendar; primary is fine. Prepare a
Desktop OAuth client and add their account to its test audience when required.
Have them download/place their own client JSON locally. Never collect their
tokens, credentials, account details or private coursework in the feedback form.

Use a new workspace: `uv run --locked syllabus-calendar --data-dir "student trial"`.
For the non-editable install, use the equivalent installed command. Do not reuse
an existing coursework database. The sample below is synthetic and can be shared.
If they lack Google access, the local part can run with `--simulate`; record the
live-calendar and reminder tasks as not run, not passed.

## Student tasks

1. Install and launch the app from the instructions. Create a course named
   `TRIAL 101`, term Fall, year 2026, with your actual IANA time zone.
2. Import [student-trial.txt](../examples/student-trial.txt). Review the source
   evidence for every proposal and keep the three drafts. Correct Assignment
   Alpha to a date/time **at least ten minutes ahead of now**. Set Important,
   tag `trial`, Not done, and a one-minute reminder. Confirm its date,
   representation and reminder. Leave the exam as a draft for now.
3. Find Project outline in Needs dates. Explain why it cannot be sent yet.
   Add a new course `TRIAL 102` without a syllabus. Manually add an undated
   `Project report`. Quit and reopen the same workspace; find both undated items.
4. Select `TRIAL 102`. Paste an announcement with a specific future date,
   for example `Project report due December 20, 2026.` (choose a future date
   when running later). Review it, match it to the existing report, accept the
   proposed date, and confirm all-day. There should still be one report.
5. Give the courses different colors using Courses → Edit. Reconfirm the two
   dated trial items after changing course settings. Show the selected week
   containing Alpha; also find Needs dates. Explain important versus done.
6. Connect Google and select your writable calendar. Set up Calendar Alerts as
   described in Google setup. If Alpha is now less than ten minutes away, move
   it ten minutes ahead and reconfirm before sending. Preview Sync. Check the
   named destination and the two events; approve only the trial writes. Open
   both Google links and verify the date/time, different course colors,
   importance/tag details and one-minute reminder. Repeat Sync; expect no changes.
7. Quit the terminal **before Alpha's reminder time**. Keep Google Calendar open
   with Alerts enabled, as described in Google setup. Record whether the actual
   notification appeared, where, expected time and observed time. A saved
   reminder setting is not a delivery result. If setup took too long, edit Alpha
   to ten minutes ahead, reconfirm, Sync and retry; record both attempts.
8. Reopen the same workspace. Mark Alpha done, confirm and Sync. Verify Done in
   Google and that its reminder has been removed. Mark Not done, change its
   date/time, reconfirm and Sync. Verify the same event updated without a duplicate.
9. Reimport the identical sample into `TRIAL 101`. Your corrected Alpha date,
   tags and item identity should remain, with no new proposal or extra event.
10. Clean up: remove Alpha and the report from their respective courses' Saved work,
    preview and approve **only those two Google deletions**, then repeat Sync.
    Confirm their links no longer show live events. Keep the local workspace
    until cleanup succeeds. Do not delete unrelated calendar events.

## Observer guidance and completion

Let the student try each task before assisting. Record their own words, the
first place they hesitate, and every hint given. Distinguish unassisted success,
assisted success, failure and not run. Do not fill anticipated answers as findings.
Use anonymous participant ID `P01`; avoid screenshots showing unrelated events.

Add the redacted results to #8, with OS/architecture, exact commit, installation
route, calendar client and notification result. Turn each blocking problem into
a linked GitHub issue, implement/review/test the fix, then repeat the affected
task with the student on the corrected build. Close #8 only after actual feedback,
blocking-fix retests and the remaining #7 gate are recorded. The student need not
provide a positive review for the trial to be useful.

## Additional native Mac acceptance for #7

On a real Mac, record macOS version, Intel/Apple Silicon and Python version.
Run the clean install and OCR probe, then perform the Google tasks above. Confirm
the OAuth browser returns successfully, quit/relaunch and reconnect using macOS
Keychain, and observe the reminder with the terminal closed. Record the browser
or native client and OS notification settings actually used. A hosted Mac CI
pass covers installation/OCR/logic only; it cannot stand in for these observations.
