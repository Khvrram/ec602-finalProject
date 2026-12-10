# Outside-student trial

This is a ready-to-run protocol for
[#8](https://github.com/Khvrram/ec602-finalProject/issues/8), **not a completed
study**. Recruit a student who did not implement the app. Allow about an hour,
plus any extra installation time. Start with the platform-specific
[Mac instructions](trial-macos.md) or [Windows instructions](trial-windows.md).
Use the [user manual](../USER_MANUAL.md) for help while performing the tasks.

At the user's request, one outside student on a Mac may supply both #7's native
acceptance and #8's usability evidence in the same session. Complete the Mac
installation/source checks first, then observe the student workflow and its real
Google login/reminder. Keep the technical evidence and usability observations
separate. A Windows volunteer can provide #8 observations while the Mac trial is
pending. Close #8 only after #7 and any blocking-fix retests are satisfied.

## Prepare the handoff

For Khurram/the observer, before inviting someone to start:

1. Send their platform instructions and the reviewed commit/PR. Confirm the
   recorded checkout has passing checks and prepare the [results form](student-trial-results.md).
2. Ask privately which Google account they will use. In the project's
   **Google Auth platform > Audience > Test users > Add users**, add that account
   and save, where External/Testing is used. Check that the audience permits the
   participant's account. [Google's consent setup](https://developers.google.com/workspace/guides/configure-oauth-consent)
   describes this configuration; school/admin restrictions may need resolution.
3. Privately provide the platform's **Desktop client configuration**,
   `google-desktop-macos.json` or `google-desktop-windows.json`, from your Cloud
   project's Clients page. The volunteer signs into their own account locally.
   Do not send your refresh/access tokens or password, and do not ask for theirs.
   They do not need access to your Cloud project or to create one themselves.
4. For a Mac session, also privately provide the three original course PDFs for
   the source checks, with permission to use them. They stay outside Git. If
   unavailable, record that portion as not run; do not substitute the text sample.
5. Arrange observation (in person or screen sharing with the student's agreement),
   or ask for detailed written observations. Note whether live observation was
   possible and every hint given. Do not require recording their sign-in screen.

Use a new workspace with the command in the platform guide. The shared sample
is synthetic. If Google access is unavailable, local practice can use
`--simulate`, but the live-calendar/reminder tasks stay **not run** and the trial
cannot close either missing live gate. No test-user invitation has been sent by
preparing these instructions.

## Student tasks

1. Install and launch using your platform guide. In **Courses**, create
   `TRIAL 101`, term Fall, year 2026, with your actual IANA time zone. These
   sample dates are fixed examples; use an explicit future date for the reminder.
2. In **Import / Add work > PDF or UTF-8 text/Markdown**, enter
   `examples/student-trial.txt`. In **Review > Import proposals**, inspect and
   **Keep as new draft** each of the three items. Then use **Review > Saved work
   > Assignment Alpha > Edit title/date/time/kind** to set a date/time at least
   ten minutes ahead of now; use end `-` for a point deadline and save. Reopen
   Alpha, choose **Importance / tags / done / reminder**, set Important `yes`,
   tag `trial`, Done `no`, reminder `1`, and save. Reopen it again and choose
   **Confirm date and representation**, inspect the preview and save. Leave
   Final exam as a draft; it is intentionally not part of the Google send.
3. Find Project outline in Needs dates. Explain why it cannot be sent yet.
   Add a new course `TRIAL 102` without a syllabus. Manually add an undated
   `Project report`. Quit and reopen the same workspace; find both undated items.
4. Select `TRIAL 102`. Paste an announcement with a specific future date,
   for example `Project report due December 20, 2026.` (choose a future date
   when running later). Review it, match it to the existing report, accept the
   proposed date, and confirm all-day. There should still be one report.
5. Give the courses different colors using **Courses > Edit selected course /
   color / defaults**: use `9` (Blueberry) for TRIAL 101 and `10` (Basil) for
   TRIAL 102. Keep other defaults. Reconfirm Alpha and the report after changing
   course settings. Show Alpha's week in **Weekly review**; also find Needs
   dates. Explain Important versus Done in your own words.
6. Connect Google and select your writable calendar. Set up Calendar Alerts as
   described in Google setup. If Alpha is now less than ten minutes away, move
   it ten minutes ahead and reconfirm before sending. Preview Sync. Check the
   named destination and the two events; approve only the trial writes. Open
   both Google links and verify the date/time, different course colors,
   importance/tag details and one-minute reminder. Repeat Sync; expect no changes.
7. Choose **Quit** **before Alpha's reminder time** (one minute before its start).
   Keep Google Calendar open
   with Alerts enabled, as described in Google setup. Record whether the actual
   notification appeared, where, expected time and observed time. A saved
   reminder setting is not a delivery result. If setup took too long, edit Alpha
   to ten minutes ahead, reconfirm, Sync and retry; record both attempts.
8. Reopen the same workspace. Check **Connections > Use saved login / choose
   calendar** and reselect the same target. Record whether the native saved login
   works and any prompt/error; do not disconnect to test this. Select TRIAL 101,
   mark Alpha done, confirm and Sync. Verify Done in
   Google and that its reminder has been removed. Mark Not done, change its
   date/time, reconfirm and Sync. Verify the same event updated without a duplicate.
9. Reimport the identical sample into `TRIAL 101`. Your corrected Alpha date,
   tags and item identity should remain, with no new proposal or extra event.
10. Clean up: remove Alpha and the report from their respective courses' Saved work,
    preview and approve **only those two Google deletions**, then repeat Sync.
    Confirm their links no longer show live events. Keep the local workspace
    until cleanup succeeds. Do not delete unrelated calendar events. If you want
    to remove the saved app login, do so only after cleanup through **Connections
    > Disconnect and remove saved authorization**. Record unrelated events/settings
    as unchanged if observed; do not include their private details in the form.

Before cleanup, expect **four saved items**: Alpha, a draft Final exam, undated
Project outline and the now-dated manual report. Expect **two Google events**,
not four. After cleanup, those two Google events should be gone; the local removed
records remain available for history. Do not delete the database to remove events.

## New setup and class-meeting checks

Use the newest reviewed revision containing #30/#31. If the setup wizard already
created `TRIAL 101`, select it instead of creating a second copy in task 1.
Record whether installation, skipping/retrying Google and reopening were clear.

In a separate course `CLASS TRIAL`, paste this synthetic source:

```text
Class times: every T TR 13:30-15:15
Professor office hours: Wednesday 09:00-10:00
```

Open **Review > Class meetings**. Check Tuesday and Thursday, with no Wednesday
office-hour event. Confirm a short future date range and exclude one matching
date. Check every resulting date/time and 15-minute reminder. Cancel once and
verify nothing was saved, then repeat and save. Sync only these trial sessions,
verify their Google dates/colors/reminders, and repeat Sync to check no duplicates.
Reimport the same text; no new sessions should be proposed. Then add a dated
`Class schedule` with two dates and one `No class` row and verify that only the
listed noncanceled sessions are used rather than a full weekly expansion.

Edit/remove any mistaken sessions through Saved work. Clean up all `CLASS TRIAL`
Google events through reviewed deletion Sync and keep the workspace until cleanup
succeeds. These additional events are separate from the four-item/two-event
deadline checklist above. Report actual observations; a synthetic source alone
does not establish compatibility with every syllabus. You may also test your own
documents privately and report the failing wording without sharing the file.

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

Follow the [Mac instructions](trial-macos.md) for version/architecture, clean
installation, actual OCR, the three supplied files, OAuth and saved Keychain
authorization. The shared workflow supplies the real Google send, closed-terminal
reminder, repeat/update and cleanup observations. One participant may supply both
sets of evidence, but record only their actual Mac architecture and client. CI
covers both architectures' installation/OCR; one person's trial does not become
two native device trials. Final acceptance still requires reviewing the results
and fixing/retesting blockers before closing #7 and then #8.
