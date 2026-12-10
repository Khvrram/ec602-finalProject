# Final delivery checklist

Sprint 5 preparation is active under [#9](https://github.com/Khvrram/ec602-finalProject/issues/9)
and [#10](https://github.com/Khvrram/ec602-finalProject/issues/10).
Sprints 1–3 are complete; Sprint 4 and Sprint 5 remain open. The project is not
yet submitted or released. Documentation/demo preparation can proceed while
native Mac and outside-student trials are unavailable.

## Requirements and current state

| Deliverable or gate | State on December 9, 2026 |
| --- | --- |
| 2–3 page `REPORT.md` | Confirmed on the course page; [working report](../REPORT.md) prepared; final trial findings and video link pending |
| Video of at most six minutes | Limit increased from five on December 8; [5:50 storyboard and Python rehearsal](demo.md) prepared; final video not recorded |
| Code and setup | Python terminal app, Google only; Windows/macOS instructions and CI; [validation record](sprint4-review.md) |
| Native Mac acceptance, #7 | Needs a Mac owner to complete login, Keychain, source-file and actual reminder checks |
| Outside-student feedback, #8 | [Trial kit](student-trial.md) ready; no participant or findings yet |
| Sole member and AI disclosure | Khurram Valiyev; code implementation and documentation creation were Codex-assisted |
| Course permission for solo work | Confirmed by the project owner on December 9: solo work was approved |
| Proposal/checkpoint and named outside user | Owner confirms that the local `PROPOSAL.md` was submitted and the checkpoint was submitted. The professor's reply approved solo work, resolving the teammate placeholder. The proposal names only a generic student; recruit and identify the actual outside user. |
| Final submission route and external deadline | Email the repository link to `jbc@bu.edu` by **December 10, 2026, 11:59 p.m. Boston time**; copy all group members; put the video link in `REPORT.md` |
| Final commit/tag, video link and submission receipt | Not yet assigned |

The [project instructions](https://curl.bu.edu/ec602/fall2026/assignments/project)
and [assignments list](https://curl.bu.edu/ec602/fall2026/assignments) were read in
the authenticated course website on December 9. The project page explicitly
records two December 8 changes: the deadline moved from 1:30 p.m. to 11:59 p.m.,
and the video limit increased from five to six minutes. There is no in-class
demonstration on December 10. The repository's state at 11:59 p.m. is graded.

## Course requirement audit

This is Track 2, a project of our own. Course requirements are distinct from
our expanded Windows/Mac and student-trial acceptance gates.

| Requirement | Evidence and remaining gap |
| --- | --- |
| `SPEC.md` before implementation | Present in the November 19 checkpoint commit `cdd6bef`; expanded in `72ad80c` before the later terminal/integration implementation. The first commit includes both spec and code, so it cannot independently prove their original writing order. |
| Installable package through `pyproject.toml` and `uv pip install` or `uv add` | Passing non-editable wheel/install/OCR probes on Windows and both Mac architectures; [install instructions](installation.md) include `uv pip install`. |
| Public function annotations and clean `ty check` | Annotation scan of the application found no missing public-function argument/return annotations; `ty check` passed on December 9. |
| One-command pytest suite | `uv run --locked --no-sync python scripts/check.py` passed **158 tests**, type and Git checks again on December 9. All four jobs passed for merged `5579dcb` in [main CI](https://github.com/Khvrram/ec602-finalProject/actions/runs/48230422804). |
| README installation and usage example | Present, with the [user manual](../USER_MANUAL.md), Mac/Windows guides, and actual install/menu verification recorded in PR #27. |
| A real outside user named in the proposal | The submitted proposal identifies only a generic student, not a specific person. Recruit and identify the actual outside user and record their needs and trial findings. The trial kit is ready; a simulated run cannot supply student feedback. |
| Two-to-three-page report with work/unfinished work, two decisions, AI log/mistake, and contributions | Working report covers these subjects; the initial draft rendered to three pages. Final findings, final layout check and actual video link remain. AI tool/use/check/rejection details are summarized inside the report and expanded in [the log](AI_LOG.md). |
| Video: app use, tests running, code shown/explained, every member speaking; six minutes or less | The storyboard now explicitly includes the test command running and `eligible()`/reminder guards explained on screen. Khurram must narrate the actual recording and be able to explain all submitted code. No final video exists yet. |
| Solo permission and earlier milestones | Owner confirmed on December 9 that this proposal and the checkpoint were submitted, and that the professor replied approving solo work. The teammate was a placeholder. Proposal was due November 5; checkpoint November 19, both at 11:59 p.m. They account for 10 and 15 project points respectively; final code, report and video account for 40, 15 and 20. |
| Final hand-in and access | Route and deadline now confirmed. Public repository currently needs no private-repository invitation; if made private, invite GitHub user `jbcarruthers`. Video must open from the instructor's BU account. No submission receipt exists. |

The Mac login/Keychain/closed-terminal reminder trial and observed student trial
remain required to close our project tickets. The course page does not impose
those exact platform trials as separate rubric items. Unfinished acceptance
does not extend the course deadline: record it honestly in the report and keep
the relevant tickets open. Do not describe preparation as actual acceptance.

## Order of completion

1. Recruit and identify the specific outside user. Solo approval, the submitted
   proposal/version and checkpoint submission are owner-confirmed. Preserve
   email evidence privately and keep the historical proposal unchanged. Its
   teammate placeholder was resolved by the professor's solo approval; the
   in-class-demo and 1:30 p.m. plans are superseded by current course instructions.
2. Complete the native Mac checklist in [the trial guide](student-trial.md#additional-native-mac-acceptance-for-7)
   and record actual OS/architecture/Python, login/Keychain behavior, source
   results, observed reminder with the terminal closed and cleanup. CI supports
   installation evidence; it cannot stand in for this account/device trial.
3. Recruit an outside student and use the [Mac](trial-macos.md) or
   [Windows](trial-windows.md) handoff plus the [results form](student-trial-results.md).
   A combined Mac/student session may collect both gates' evidence; Windows
   observations may be collected while Mac acceptance is pending. Retain actual
   confusion, feedback and assistance; close #8 only after #7 and any blocking
   retests pass. Do not fill the form with an agent's simulated run.
4. Turn blocking findings into GitHub tickets, implement/review fixes, and retest
   affected workflows plus the shared checks. Reconcile README, SPEC, report,
   AI log and demo with the accepted behavior. Add actual feedback and its
   disposition to the report; close #7/#8 only with their required evidence.
5. Run `uv run --locked --no-sync python scripts/check.py`, follow relevant manual
   examples, and separately review the entire diff before committing. Push a PR;
   all four GitHub jobs must pass on its exact head before merge. Record the
   demonstrated clean commit and CI URL. Changes after validation need the
   appropriate checks again.
6. Record the [Google demo](demo.md) at the verified version in at most six
   minutes, including tests running, actual code explained and the real received
   notification. Put its viewable link in `REPORT.md`. Check playback and cleanup.
   Finish #9 only when the report and user documentation include the actual
   acceptance results.
7. Check who can view each link. Fill the record below
   with the repository/report/video for the same verified version. If a release
   tag is required or chosen, create it at that version after validation; never
   point it at an unreviewed follow-up.
8. Submit by email by **December 10 at 11:59 p.m.**, retain the sent-email
   confirmation and verify accessible links. Close #10, Sprint 5 and the final tracker only after the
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
| Solo permission and prior milestone confirmations | Owner confirms proposal/checkpoint submission and the professor's reply approving solo work; actual outside student still to be identified |
| Submission route and external deadline | Email `jbc@bu.edu`, copy all group members; December 10, 2026, 11:59 p.m. Boston time |
| Submission timestamp and receipt | Not submitted |

## Submission email draft

Send only after replacing the video placeholder in `REPORT.md`, checking access,
and recording the actual demonstrated version. This draft has not been sent.

```text
To: jbc@bu.edu
Cc: all other group members, if any
Subject: EC602 final project — Syllabus to Calendar — Khurram Valiyev

Professor Carruthers,

My Track 2 final project repository is:
https://github.com/Khvrram/ec602-finalProject

REPORT.md contains the report and the video demonstration link.
The demonstrated commit is: [replace with actual full SHA]
The report records the delivered work, validation, AI assistance and any
unfinished work.

Khurram Valiyev
```

Keep account IDs, credentials, raw private transcripts and original course PDFs
out of this public record. Link sanitized review evidence instead. Do not
describe a rehearsal transcript, CI run or prepared checklist as a final video,
outside-user trial or completed submission.
