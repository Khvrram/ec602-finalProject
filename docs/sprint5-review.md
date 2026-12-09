# Sprint 5 documentation and demo preparation

Scope: [#9](https://github.com/Khvrram/ec602-finalProject/issues/9) and
[#10](https://github.com/Khvrram/ec602-finalProject/issues/10), prepared in parallel
with the remaining Sprint 4 trials at the user's request. Baseline: merge
`e40ea2b1a3cc985922d0a04cd07ac97ea17c6819`. This is partial delivery. No final
video, release, native Mac trial, outside-student feedback or submission is
claimed. Both tickets and the Sprint 5 milestone remain open.

**December 9 update:** the authenticated course page is now checked. The final
deadline is December 10 at 11:59 p.m., the video limit is six minutes and the
submission route is email. [Delivery](delivery.md) contains the current rubric
audit. The evidence below describes the earlier preparation; the then-unknown
route and five-minute limit are historical, not current instructions.

## Design and document review

The README now provides a first-course path, organization/reminder behavior,
the observed result for each supplied PDF and links to the report/demo/delivery
status. The specification and Sprint 4 matrix distinguish passing Windows/Mac
CI from the native Mac account/notification trial. Google only, Python only,
Windows/macOS targets and incomplete/no-syllabus workflows remain in scope.

`REPORT.md` describes delivered/unfinished work, two decisions with alternatives
and tradeoffs, evidence, actual sole-member contributions and Codex assistance.
The member statement and 2–3 page/five-minute requirements were confirmed by the
user on December 8. The external course page was unreachable; the submission
route and deadline remain unknown. No trial observations were invented.

The Python rehearsal delegates to the real Terminal, Store and SimulatedProvider;
it adds no alternate production implementation. It refuses existing output
folders, retains synthetic state/transcripts for practice, records HEAD/dirty
state and labels simulation explicitly. A fixed clock makes the expected state
repeatable. The final video guide instead requires future times and actual
Google results, with a labeled wait for the received reminder.

## Local validation, December 8, 2026

| Check | Observed result |
| --- | --- |
| `uv run --locked --no-sync python scripts/check.py` | 158 tests passed on Windows Python 3.13; project-wide type and Git checks passed |
| `uv run --locked --no-sync python -m scripts.rehearse_demo --output "output/demo rehearsal"` | Six real-menu chapters passed; 2 courses, 3 items, 1 Needs date, 2 simulated events, 0 repeat operations |
| Rehearsal state | Correction/importance/tag retained; later announcement kept the manual item's ID; Done suppressed Alpha's alarm; restart/re-import preserved state and remote IDs |
| New behavioral tests | Independently check expected saved state and preserve an existing output folder; path includes spaces and Unicode |
| Documentation references | All 84 local links/heading anchors across 20 tracked Markdown files resolve; external course page remains unavailable |
| Interactive reopen | Launched the documented `syllabus-calendar --simulate --data-dir "output/demo rehearsal/workspace"`; selected the week of December 16; saw Blueberry Done Alpha, Basil report and separate undated outline; repeated Sync had no changes; quit successfully |
| Report layout | 1,124 whitespace-delimited Markdown words; temporary US Letter rendering at 11pt Helvetica / 14pt leading, 1-inch side margins, produced 3 pages; all rendered pages visually inspected |

The rehearsal summary identifies baseline `e40ea2b` with `working_tree_dirty:
true`: this was the uncommitted preparation under review, not a clean release.
`google_delivery_observed` and `notification_observed` are both false. Prior live
Google results remain in [Sprint 3](sprint3-review.md) and
[Sprint 4](sprint4-review.md); they were not rerun for this docs/helper change.
The Markdown is the report deliverable; the temporary PDF only checked length
and layout. Pagination can vary with renderer settings.

## Findings and separate second pass

The first helper run exposed an unrecognized demo phrase, “Reading response,”
and a subsequent review found a missing course argument when inspecting pending
proposals. The example now uses the supported “Project report” wording and checks
every course; the README/report explain manual entry for unrecognized terms.
Both helper tests and the full suite passed after those fixes. The helper also
reports exhausted script answers with the chapter/prompt, retaining its
transcript for diagnosis.

A separate completed-diff review checked all new files as well as existing-file
changes: statement provenance, menu labels, safe output handling, no Google
connection from the rehearsal, dependency/scope preservation, and explicit final
acceptance gates. It corrected the confirmation action to **Confirm date and
representation**, made reopening a corrected proposal explicit, and required
selecting DEMO 101 before the final recorded completion flow. Review is by the
same agent, not an independent person or agent. Local documentation links and
examples passed before commit; exact-head four-platform CI is a merge gate
and its result belongs in the linked PR.

No runtime dependencies or packaged application behavior changed. Existing
fresh-install/OAuth instructions are retained and cross-checked against the
Sprint 4 installation/live evidence; no additional live sign-in was needed.
The same clean-wheel/OCR probe still runs in every PR CI job.

## Remaining delivery

Complete #7's real Mac trial, #8's outside-student trial and any blocking fixes;
then update actual feedback in the report, record/play back the Google
demonstration of at most six minutes at the final verified commit, and submit
by the confirmed email route. [The delivery record](delivery.md) tracks actual
evidence and the remaining course confirmations. Preparation does not close
#9/#10 or the project board.

## Course audit validation, December 9, 2026

The signed-in project page and assignments list confirmed the current deadline,
submission route, six-minute video limit and Track 2 rubric. Public retrieval
had reached Google sign-in rather than the instructions. The local proposal
was read without changing it; the owner confirmed that this version and the
checkpoint were submitted, and that the professor's reply approved solo work.
The teammate was a placeholder. The submitted proposal's generic outside user
still needs to become an identified trial participant.

The current application matched merged `5579dcb`; all four main CI jobs passed
in [run 48230422804](https://github.com/Khvrram/ec602-finalProject/actions/runs/48230422804).
After the documentation corrections, the shared command passed 158 tests,
`ty` and Git checks again. The application annotation scan found no missing
public-function argument or return annotations. All 115 local documentation
links/anchors resolved across 23 Markdown files. The revised working report
rendered to three US Letter pages at 11-point Helvetica with 14-point leading;
all three pages were visually inspected. Pagination depends on the renderer
and must be rechecked when adding final trial findings and the video link.

The storyboard now reserves 30 seconds for tests actually running and 45 seconds
for code on screen with explanation; the total is 5:50, under the six-minute
limit. Its named functions and test were checked against the current code.
No runtime code, dependencies, account state or historical proposal changed;
new behavioral tests are not needed for this documentation correction. The
report, video and acceptance tickets remain open.

A separate full diff review checked the six changed documents against the
course page, current code and confirmed evidence before committing. It retained
unobserved trial/video fields instead of treating prepared artifacts as
completed milestones. The owner's subsequent proposal/approval confirmations
were incorporated and reviewed separately; no original proposal was rewritten.
GitHub CI for the documentation PR remains a merge gate.
