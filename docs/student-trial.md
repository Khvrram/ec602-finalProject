# Outside-student trial

Recruit a student who did not implement the app. A Mac student can cover both
[#7](https://github.com/Khvrram/ec602-finalProject/issues/7) and
[#8](https://github.com/Khvrram/ec602-finalProject/issues/8). A second student has
run the app on a Mac. Allow about an hour plus installation.

Start with the [Mac](trial-macos.md) or [Windows](trial-windows.md) guide. Return the
[results form](student-trial-results.md); use the [manual](../USER_MANUAL.md) when needed.

## Student tasks

1. **Setup:** create `TRIAL 101` with the intended year and your IANA time zone.
   If the wizard created it, select it rather than making another.
2. **Import/review:** import `examples/student-trial.txt` and keep all three proposals.
   Its dates are fixed in December 2026; if they have passed, edit them to future dates first.
   In **My work / edit dates > Alpha > Custom / fix**, set Alpha at least ten minutes
   ahead, leave End blank, check Important, add tag `trial`, leave Done unchecked,
   set reminder `1`, then **Save and confirm**. Keep Final exam a draft and Project outline undated.
3. **No syllabus/restart:** create `TRIAL 102` with a manual undated `Project report`.
   Use **Add exam or special date**, set type Assignment, and leave Date blank.
   Quit/reopen the same workspace. Paste a report announcement with an explicit
   future date; in **Review suggested work**, accept the suggested merge, then
   confirm through **My work**. Leave Start blank for all-day.
   Expect one report, with the same identity.
4. **Organization:** set course colors 9 and 10; reconfirm affected work. Show
   Alpha's week and Needs dates. Explain Important versus Done in your own words.
5. **Google:** connect/select a writable calendar. Move/reconfirm Alpha if now less
   than ten minutes away. Approve the two-event preview, open the links, and verify
   dates, colors, tags and the alarm. Repeat Sync: no changes.
6. **Reminder:** follow the [notification test](../USER_MANUAL.md#reminders) with
   Python closed. Record expected/actual times and client/device. Retain missed
   attempts before moving Alpha, confirming/Syncing and retrying.
7. **Saved login/edits:** restart and reuse the saved login/target. Record credential-store
   prompts. Mark Alpha Done, confirm/Sync and check alarm removal. Mark Not done,
   change its time, confirm/Sync and verify the same event updates. Reimport the
   sample: corrections remain and no new proposals appear.
8. **Cleanup:** remove Alpha/report through reviewed deletion Sync, repeat Sync
   and verify absence. Keep the workspace until cleanup succeeds; disconnect afterward.

Before cleanup: **four saved items, two Google events**. The draft exam and undated
outline must not be sent. Deleting a workspace does not delete Google events.

## Class-meeting checks

In a separate `CLASS TRIAL` course, paste:

```text
Class times: every T TR 13:30-15:15
Professor office hours: Wednesday 09:00-10:00
```

Review Class meetings: expect Tuesday/Thursday, no Wednesday office hours. Confirm
an inclusive short future range, exclude one matching day, and check every date,
color and 15-minute reminder. Open **Show source details**; cancel once and verify nothing saved,
then repeat and save. Sync, verify events, and repeat Sync/reimport without duplicates.

Next paste a dated `Class schedule` with two future dates and one `No class` row.
Expect only listed noncanceled dates, not weekly expansion (weekly days are filled in only when the same text also states a weekly pattern, and then a `Check:` line says so). Existing dates must not
duplicate. Remove all trial classes through reviewed Sync and verify cleanup.

## Return results

Send observations, assistance, failures and the student's own feedback privately to
Khurram. Redact credentials and unrelated calendar content before GitHub publication.
Open blocker tickets and repeat affected tasks on the fixed build. Close #7 only
with native evidence; #8 also requires feedback, blocking retests and the #7 gate.

## Reference: owner preparation

Provide a reviewed revision with passing CI, invite the Google account, and privately
supply the platform's Desktop client JSON. For original-source checks, provide the
PDFs with permission; missing checks remain **not run**.

Observe with consent or request written results. Let the student try first; record
hints and distinguish unassisted, assisted, failed and not run. Identify the person
and needs privately; use `P01` publicly. Simulation and agent trials do not establish
human feedback or notification delivery. A Mac session covers only that device's
architecture/client; follow its [native checks](trial-macos.md#native-checks).
