# Outside-student trial

Recruit a student who did not implement the app. Allow about an hour plus installation. A Mac student can provide both [#7's platform evidence](https://github.com/Khvrram/ec602-finalProject/issues/7) and [#8's usability feedback](https://github.com/Khvrram/ec602-finalProject/issues/8). Neither trial has run yet.

Start with the [Mac](trial-macos.md) or [Windows](trial-windows.md) guide. Use the [manual](../USER_MANUAL.md) for help and the [results form](student-trial-results.md) for observations.

## Prepare the handoff

Khurram should provide the reviewed revision with passing CI, invite the student's Google account under **Google Auth platform > Audience > Test users**, and privately supply the appropriate Desktop client JSON. For Mac source checks, also provide the three original PDFs privately, with permission. Missing source/account checks must be recorded as not run.

Observe with the student's agreement, or request detailed written results. Let them try before helping; record every hint and distinguish unassisted, assisted, failed and not run. Identify the actual student and their needs privately; use participant ID `P01` in public results. Simulation is useful practice but cannot supply live Google/reminder evidence.

## Student tasks

1. **Setup:** follow your platform guide in a fresh workspace. Create `TRIAL 101` with the intended year and your actual IANA time zone. If the wizard created it, select it instead of creating another.
2. **Import and review:** import `examples/student-trial.txt`. Inspect and keep all three proposals. Edit Assignment Alpha to a date/time at least ten minutes ahead, with end `-`; set Important `yes`, tag `trial`, Done `no`, reminder `1`. Confirm it. Leave Final exam as a draft and Project outline in Needs dates.
3. **No syllabus and restart:** create `TRIAL 102` and manually add an undated `Project report`. Quit and reopen the same workspace; find both undated items. Paste an announcement giving the report an explicit future date. Match it to the saved report, accept the date and confirm all-day. There should still be one report.
4. **Organization:** choose course colors `9` (Blueberry) and `10` (Basil), then reconfirm affected items. Show Alpha's week and Needs dates in Weekly review. Explain Important versus Done in your own words.
5. **Google:** connect your account and choose a writable calendar. Enable [Calendar Alerts](google-calendar.md#sync-and-reminders). If Alpha is now less than ten minutes away, move it and reconfirm. Preview the destination and two events, approve, then open their Google links. Verify dates/times, colors, tags and Alpha's one-minute reminder. Repeat Sync; expect no changes.
6. **Notification:** quit Python before the alarm time. Keep Calendar open and the computer awake. Record expected and observed reminder times, client/device and actual result. If missed, retain that result, move Alpha into the future, confirm/Sync and retry.
7. **Saved login and edits:** reopen the same workspace; use **Connections > Use saved login / choose calendar** and select the same target. Record any credential-store prompt or error. Mark Alpha Done, confirm/Sync and verify its alarm is removed. Mark Not done, change its date/time, confirm/Sync and verify the same event updates. Reimport the sample; local corrections should remain without new proposals.
8. **Cleanup:** remove Alpha and the report through Saved work, preview/approve only their Google deletions, then repeat Sync and verify they are gone. Preserve the workspace until cleanup succeeds. Disconnect only afterward if desired.

Before cleanup, expect four saved items and two Google events: Alpha and the report are sent; the draft exam and undated outline are not. Local removed records remain as history. Deleting a database does not remove Google events.

## Class-meeting checks

In a separate course `CLASS TRIAL`, paste:

```text
Class times: every T TR 13:30-15:15
Professor office hours: Wednesday 09:00-10:00
```

Open **Review > Class meetings**. Expect Tuesday/Thursday and no Wednesday office hours. Confirm a short future semester range and exclude one matching day. Check all dates/times, the course color and 15-minute reminder. Use `details` to inspect evidence. Cancel once and verify no sessions were saved; repeat and save. Sync, verify Google sessions, and repeat Sync/reimport without duplicates.

Then paste a dated `Class schedule` with two future dates and one `No class` row, using a fresh short range. Expect only listed noncanceled dates, not weekly expansion. Retained existing dates must not duplicate. Remove all trial classes through reviewed deletion Sync and verify cleanup. Report confusing prompts or privately tested syllabus wording that fails; no original file is required in public feedback.

## Additional native Mac acceptance for #7

The [Mac guide](trial-macos.md) adds clean installation, actual OCR and original-source checks. Record actual OS/chip, OAuth, saved Keychain authorization, closed-terminal reminder and cleanup. CI covers installation on both architectures; one student's device supplies native observations only for its own architecture/client.

## Return and review

Send the [results form](student-trial-results.md) privately to Khurram. Include the student's own words, assistance, failures and suggested changes; positive feedback is not required. Redact credentials, account details and unrelated calendar content before posting evidence to GitHub. Open tickets for blockers and repeat affected tasks on the fixed build. Close #7 only with its evidence; close #8 after feedback, blocking retests and the remaining #7 gate are satisfied.
