# Final delivery checklist

Sprint 5 preparation is active under [#9](https://github.com/Khvrram/ec602-finalProject/issues/9)
and [#10](https://github.com/Khvrram/ec602-finalProject/issues/10).
Sprints 1–3 are complete; Sprint 4 and Sprint 5 remain open. The project is not
yet submitted or released. Documentation/demo preparation can proceed while
native Mac and outside-student trials are unavailable.

## Requirements and current state

| Deliverable or gate | State on December 8, 2026 |
| --- | --- |
| 2–3 page `REPORT.md` | Requirement confirmed by user; [working report](../REPORT.md) prepared; final trial findings pending |
| Five-minute video | Requirement confirmed by user; [script and Python rehearsal](demo.md) prepared; final video not recorded |
| Code and setup | Python terminal app, Google only; Windows/macOS instructions and CI; [validation record](sprint4-review.md) |
| Native Mac acceptance, #7 | Needs a Mac owner to complete login, Keychain, source-file and actual reminder checks |
| Outside-student feedback, #8 | [Trial kit](student-trial.md) ready; no participant or findings yet |
| Sole member and AI disclosure | Khurram Valiyev; code implementation and documentation creation were Codex-assisted |
| Final submission route and external deadline | Unknown; do not infer them from old planning dates |
| Final commit/tag, video link and submission receipt | Not yet assigned |

The referenced [course instructions](https://curl.bu.edu/ec602/fall2026/assignments/project#the-demonstration)
could not be reached on December 8. The user confirmed the recorded report/video
requirements despite that outage. Confirm the destination, link permissions and
external deadline separately when the course route becomes available.

## Order of completion

1. Complete the native Mac checklist in [the trial guide](student-trial.md#additional-native-mac-acceptance-for-7)
   and record actual OS/architecture/Python, login/Keychain behavior, source
   results, observed reminder with the terminal closed and cleanup. CI supports
   installation evidence; it cannot stand in for this account/device trial.
2. Recruit an outside student and use the [Mac](trial-macos.md) or
   [Windows](trial-windows.md) handoff plus the [results form](student-trial-results.md).
   A combined Mac/student session may collect both gates' evidence; Windows
   observations may be collected while Mac acceptance is pending. Retain actual
   confusion, feedback and assistance; close #8 only after #7 and any blocking
   retests pass. Do not fill the form with an agent's simulated run.
3. Turn blocking findings into GitHub tickets, implement/review fixes, and retest
   affected workflows plus the shared checks. Reconcile README, SPEC, report,
   AI log and demo with the accepted behavior. Add actual feedback and its
   disposition to the report; close #7/#8 only with their required evidence.
4. Run `uv run --locked --no-sync python scripts/check.py`, follow relevant manual
   examples, and separately review the entire diff before committing. Push a PR;
   all four GitHub jobs must pass on its exact head before merge. Record the
   demonstrated clean commit and CI URL. Changes after validation need the
   appropriate checks again.
5. Record the [five-minute Google demo](demo.md) at the verified version, including
   the real received notification. Check playback and cleanup. Finish #9 only
   when the report and user documentation include the actual acceptance results.
6. Confirm the submission route and who can view each link. Fill the record below
   with the repository/report/video for the same verified version. If a release
   tag is required or chosen, create it at that version after validation; never
   point it at an unreviewed follow-up.
7. Submit by the confirmed route, retain the receipt/confirmation and verify
   accessible links. Close #10, Sprint 5 and the final tracker only after the
   required delivery is actually recorded. Keep unknown fields pending.

## Final delivery record

Fill this record from observed results. The current placeholders are deliberate.

| Field | Value |
| --- | --- |
| Exact demonstrated commit (full SHA) | Pending final validation/recording |
| Release tag, if used | Pending decision; none created |
| Exact-commit CI evidence | Pending final version; preparation CI belongs in its PR |
| Repository link at demonstrated commit | Pending |
| Report link at that same commit | Pending |
| Setup instructions link at that commit | Pending |
| Video link, duration and recording date | Pending |
| Video playback and viewer access check | Pending |
| Mac trial evidence | Pending #7 |
| Student findings and fixed/open issues | Pending #8 |
| Demo-event cleanup evidence | Pending final recording |
| Submission route and external deadline | Unknown |
| Submission timestamp and receipt | Not submitted |

Keep account IDs, credentials, raw private transcripts and original course PDFs
out of this public record. Link sanitized review evidence instead. Do not
describe a rehearsal transcript, CI run or prepared checklist as a final video,
outside-user trial or completed submission.
