# AI-use log

## README and manual access, December 9, 2026

At the user's request, Codex shortened the README to setup, basic use, checks
and documentation links. The full user manual moved to root `USER_MANUAL.md`
and is linked prominently from the README. Links in the manual and trial
guides were updated; the former manual path points to its new location.
PDF test details remain in the validation/report documents. The original
manual's instructions were preserved; no application behavior changed.

## Course requirements audit, December 9, 2026

Codex checked the authenticated course project page, assignments list and
GitHub state. Direct public retrieval reached a sign-in page; the in-app browser
exposed the actual instructions. The deadline changed on December 8 to December
10 at 11:59 p.m.; the video limit became six minutes, and the final repository
link is submitted by email with the video linked in `REPORT.md`.

Review found that the earlier demo timeline omitted an explicit test run and
actual code shown and explained on screen. Both now have time in the storyboard.
The report now contains a short AI-use/check/rejection summary as well as this
longer log's link. The owner then confirmed solo approval and checkpoint
submission. Codex found and read the local proposal; it still contains a
teammate placeholder and a generic outside user. The owner confirmed that this
version was submitted and that the professor replied approving solo work,
resolving the teammate placeholder. The actual outside student still needs to
be recruited/identified. No trial, video or final submission was invented.
The dated entries below retain what was known at the
time; current requirements are in
[delivery](delivery.md).

## Checkpoint

Codex helped draft and simplify the PDF/text date extractor. Tests covered date
formats, uncertainty, and JSON saving. The initial assumption that the EC602 PDF
had selectable text was wrong; empty extraction and visual inspection showed
that local OCR was necessary. The application itself does not call an LLM.

## Sprint 1

Codex prepared the final specification, source labels and synthetic acceptance
examples, test-discovery/CI configuration, review workflow, and calendar setup
instructions. Sources were visually reviewed; source identities and per-page
reader routes were checked against the actual local PDFs. Calendar documentation
was researched, but no live account proof is claimed.

An initial type-check configuration used `include = ["."]`. The first run printed
success with a warning that no Python files were found. The warning was caught
in output review and the include pattern was corrected to `**/*.py`. A deliberate
nested type error was then rejected by the shared check command. A separate
nested failing test was also discovered and rejected. Both temporary probes
were removed before the final passing run and commit.

Review/testing evidence and remaining gates are recorded in
[sprint1-review.md](sprint1-review.md) and the linked GitHub issues/PR. No feature
is marked complete solely because generated code, a fixture or a document exists.

## Python implementation requirement

At the user's request, Codex made the Python-only implementation requirement
explicit in the specification, review workflow, and calendar proof instructions.
This documentation change also applies to future authorization clients and
helper scripts; it adds no new application behavior.

## Credential instructions and platform targets

Codex expanded the account setup instructions from current Google/Notion
documentation and recorded Windows/macOS as the only support targets. CI now
targets Windows and Apple Silicon macOS. Lockfile review found that ONNX Runtime
has no Intel macOS wheel; Intel compatibility remains open for final validation.
The earlier Sprint 1 Windows/Ubuntu evidence remains historical evidence.

## Google-only scope

The user removed Notion on 2026-12-08 and chose to use an existing Google calendar.
Codex narrowed the specification, setup/proof plan, and GitHub work to Google
Calendar, retaining course colors, tags, done status, reminders, weekly review,
all input cases, Python, and Windows/macOS targets. Primary-calendar testing uses
recorded test event IDs plus app/run metadata; it does not modify unrelated work
or calendar-wide settings. Both expected Google client files exist locally; only
their existence was checked, not their contents or account authorization.

## Standalone Google capability experiment

Codex implemented the Python OAuth and controlled-event proof for #17, using
current Google and OAuth-library documentation. Both Desktop files were then
validated privately; the user completed Google's consent screen. The Windows
experiment created/updated the two planned events, exercised partial-batch and
lost-response recovery, and verified repeat operations against the same IDs.
Human-visible colors, actual reminder receipt, and cleanup are recorded separately
in [google-proof-review.md](google-proof-review.md), with no completion inferred
from stored reminder settings alone.

Review found an incorrect local-time duration calculation around the daylight-saving
fold and an external-version check that was too permissive before cleanup. The
implementation was corrected and regression tests added before live writes.
Tests use fake services and synthetic credentials; actual refresh tokens remain
in the native credential store. No secrets or raw account responses were logged
or committed. The production terminal/calendar integration remains later work.

The user supplied a screenshot confirming the two course colors but reported no
first reminder. That failed observation was retained. After the user signed into
the separate in-app browser, Codex inspected the existing Alerts setting, ran a
fresh test, and directly observed the Calendar alert plus its event-specific
reminder banner with the Python proof process exited. Both runs were cleaned up;
repeat cleanup and the visible calendar confirmed removal. The evidence records
the browser-open condition and does not claim notification delivery with every
Calendar client closed or native macOS delivery.

## Sprint 2 local workflow

Codex implemented typed course/work/source records, conservative work extraction,
SQLite storage, explicit source proposals and merges, organization, a terminal
menu, and a resumable sync coordinator with a persistent local simulation.
All authored executable code is Python. No LLM service participates in extraction.
The real supplied PDFs were read using the text/OCR route and compared against
the independently labeled answers from Sprint 1. Tests use synthetic documents
and deterministic provider failures, including lost responses and external edits.

Initial testing caught plural presentation headings being skipped, multiple tasks
in a single pasted paragraph, and a type-check failure in terminal presentation.
Those were corrected before commit. Manual terminal use and a separate full diff
review are recorded in [sprint2-review.md](sprint2-review.md). Review evidence does
not claim a separate human or independent-agent review. Production Google
delivery, closed-terminal reminders through the production app, full platform
validation and the student trial remain later sprint gates.

## Sprint 3 Google integration

Codex moved the existing Desktop OAuth implementation into the packaged Python
application, retaining the proof CLI and native token namespace. It implemented
the Google provider, connection lifecycle, semantic response verification, event
links, safe recreation, selected-week review, failure visibility and ICS export.
Tests exercise realistic Google response normalization, lost responses,
conditional writes, read-only/account changes, protected events, reminder rules,
export formatting and terminal connection/export journeys.

Codex used the user's already-authorized Desktop credentials for an isolated
primary-calendar trial with two synthetic events. Production terminal previews
and the production adapter performed the writes. Test data, account identifiers,
tokens and raw transcripts stay outside Git. The final observations, separate
second-pass review and validation results are in [sprint3-review.md](sprint3-review.md).
This is agent-assisted implementation and review, not an independent human review.

## Sprint 4 validation and trial preparation

Codex added installed-package/real-OCR validation, a Windows/ARM Mac/Intel Mac CI
matrix, Python 3.13 compatibility and an Intel-specific OCR runtime dependency.
It rejected an older cryptography wheel with known advisories and kept the
current source build with documented Intel prerequisites. It extended acceptance
of the three supplied PDFs through review, organization, reload and simulated
Sync, and prepared an outside-student guide, synthetic input and blank result form.

Codex also ran an isolated production Google trial using the supplied source
labels and a synthetic no-syllabus item, including controlled reply loss after
a successful write. Evidence and remaining gates are in [sprint4-review.md](sprint4-review.md).
No Mac owner or outside student participated; their acceptance results remain
unknown. Review is by the same agent in separate passes, not independent human
or separate-agent review. Private inputs, account data and transcripts stay local.

## Sprint 5 documentation and demo preparation

The user authorized preparation while Mac/student trials remain unavailable,
confirmed the 2–3 page report and five-minute video requirements, and confirmed
that Khurram Valiyev is the sole member. Both code implementation and document
creation were Codex-assisted. Codex drafted the report, expanded the README,
reconciled specification/evidence, and prepared a timed demo guide, delivery
checklist and Python terminal rehearsal. It used repository/source inspection,
GitHub issue/CI reads and tracker updates, pytest/type checks, a real local
terminal session, and ReportLab/Poppler for a temporary report layout check.
No final video, student feedback or native Mac observation was fabricated.

The initial demo announcement said “Reading response due December 17, 2026.”
The real menu rehearsal produced zero proposals and exhausted its scripted
answers. Inspection showed that the conservative work-term rules do not
recognize that phrase. Codex corrected the demo to “Project report,” documented
the manual-entry fallback and reran the journey. This repaired the example; it
did not silently expand extraction claims. Review also corrected a missing
course argument in the helper's proposal check and inaccurate confirmation-menu
wording in the draft documentation.

The report retains the earlier type-check configuration mistake and its
deliberate failure-probe correction. The current preparation was checked against
actual code, prior live evidence and the user's contribution statement; review
remains separate passes by the same agent. The course page was unreachable and
the submission route remains unknown. [Sprint 5 evidence](sprint5-review.md)
records the local checks and open delivery gates; exact-commit CI is linked in
the preparation PR before merge. The app still uses no LLM service.

## User manual and Mac/Windows trial handoff

At the user's request, Codex wrote the general user manual and separate Mac and
Windows volunteer instructions, expanded the common task checklist/results form,
and clarified the owner's Google test-audience/client-file preparation. The
volunteer signs into their own account; preparation does not send an invitation
or share credentials. A combined outside-student Mac session may supply both
tickets' evidence, while #8 closure still waits for #7 and any blocking retests.

Codex checked installer/consent/notification guidance against official uv and
Google documentation, and menu/state behavior against the application. A local
Python driver exercised the actual terminal sequence with a simulated provider:
four saved items, two confirmed calendar items, unchanged identities across
updates/re-import, and only those two deletions during cleanup. It produced no
Google, Keychain or human-trial evidence. The full shared checks and a separate
document diff/link review are recorded in the handoff PR before merge.

Review corrected the earlier handoff's implication that every invited tester
must create/download their own Cloud client, made native saved-login reuse an
explicit observation, and distinguished the draft exam from the two sent items.
The separate final diff review placed saved-login reuse after initial Google
authorization, clarified returning the form by email/document, and checked all
110 local links/anchors across 23 Markdown files. All 158 tests, type checks and
Git checks passed before commit. No actual native Mac trial was run here.
No runtime code or dependency change was needed, and no new tests were added for
prose. Mac observations and outside-student feedback remain uncollected.


## December 9: automatic setup and class meetings (#30/#31)

Codex implemented the Python bootstrap, guided setup, class-schedule parser,
review/persistence, tests and documentation after the owner confirmed the scope.
The review rejected unconditional weekly expansion and borrowing nearby office
hours. Tests exposed a partial `Tue + Thu` parse and lost no-class labels split
from their dates; these were corrected. An office-hour schedule boundary and an
assumption of globally installed uv were also corrected during separate review.
The [feature review](setup-meetings-review.md) records actual commands, limitations
and reference results. Automated/simulated checks are not native Mac or student
feedback. The owner retains private documents for independent testing.
