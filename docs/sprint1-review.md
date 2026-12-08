# Sprint 1 review evidence

Historical evidence for PR #18. The user subsequently removed Notion on
2026-12-08; current Google-only scope and pending proof are in `SPEC.md` and
`calendar-proof.md`. References below describe the original reviewed change.

This change addresses the specification (#1), reference inputs (#2), and quality
workflow (#16), and prepares setup instructions for #17. The live calendar proof
is still open. This record describes checks actually performed; future terminal
features are specified but are not implemented by this change.

## Local environment and checks

- Baseline: `cdd6befb77460b4c7f57cef5f45aba081fc8306b`; a clean isolated worktree.
- Windows, Python 3.14.6, uv 0.12.10. `uv sync --locked` created a fresh project
  environment and installed the 29 locked packages without changing `uv.lock`.
- Baseline: three pytest tests passed, and type checking passed.
- Final shared command: `uv run --locked --no-sync python scripts/check.py`.
  Ten tests passed; project-wide type checking and both Git whitespace checks
  passed. No live account or raw course PDF is required by this command.
- Test-discovery probe: a temporary failing test under `tests/discovery_probe/`
  produced one failure and ten passes; the command exited with failure.
- Type-discovery probe: after removing that test, a nested `int` assigned a string
  produced `ty`'s invalid-assignment error after the ten tests passed. The command
  again exited with failure. Both probes were removed before the final run.

The first attempted `ty` include setting (`["."]`) reported no files. Review
caught the warning and changed it to `["**/*.py"]`; the nested error probe proves
the corrected configuration actually checks new modules. New reader tests cover
real synthetic PDF text layers, mixed text/OCR routing, empty OCR, UTF-8 BOM/page
boundaries, unsupported files, and source identity/route mismatches. OCR is faked
at the boundary in CI, while local OCR was exercised separately below.

## Manual source and command checks

`scripts/verify_samples.py` was run with all three original local paths. Each
passed its SHA-256 and page-route check: both three-page EC602 versions use OCR;
the four-page EC719 PDF uses text on every page. The files were not modified.

Reference labels were independently checked against rendered source pages,
including both EC602 exam rows/context, print dates, ordinary classes/holidays,
the later meeting changes, and EC719's undated coursework. Reference JSON is
acceptance data, not a claim that future extraction/merging tests already pass.

The existing CLI was used with `--year 2026` and ignored `tmp/` outputs:

- EC719 text PDF: saved zero date candidates, with zero flagged for review.
  It does not yet extract the useful undated work described in the reference data.
- Later EC602 website PDF (`course2.pdf`): real local OCR saved 33 date mentions,
  all 33 flagged for review. These include ordinary schedule/print content;
  filtering to actual work belongs to the later extraction ticket.

## Contract walkthrough and second review

The written design was walked through for the following journeys. These are
contract reviews, not demonstrations of a terminal interface that exists today.

| Journey | Reviewed outcome |
|---|---|
| PDF import | Preserve evidence and OCR flags; review uncertain dates before confirmation and Sync |
| No syllabus | Save a course and undated item; no event, reminder or overdue date is invented |
| Later announcement | Match/review a date for the same item; preserve local edits and identity |
| Changed or conflicting source | Show proposed changes/conflicts; absence does not delete work |
| Selected-destination Sync | Send only confirmed revisions to chosen targets; preserve pending changes and per-target results |
| Retry, shared calendar, external edit | Reconcile persistent operations and canonical identity; require review for conflicts |
| Removal/completion | Preview owned-event deletions; keep done state separate and update reminders on explicit Sync |

A separate pass reviewed the complete proposed diff after the initial tests:
specification, source labels, synthetic scenarios, scripts/tests, CI, and docs.
The new source verifier uses an immutable typed record and returns mismatches
without altering inputs. Tests exercise boundaries with independent expectations.
The production extractor and lockfile are unchanged. No abstraction or adapter
was added without an implemented responsibility.

Review fixes included the `ty` discovery pattern, explicit PR-head checkout for
CI, repeated-header negative labels, and wording that separates implemented
checkpoint behavior from the final specification. Markdown links/examples and
fixture structure were checked; affected checks were rerun after changes.

The formerly tracked EC602 PDF is removed from the repository's current tree,
but local originals remain available. This is not a history rewrite. No tokens,
credentials, temporary failure probes or generated OCR output are included.

## Delivery and remaining gate

The linked PR records the actual commit and GitHub run results after pushing.
GitHub Actions must pass on Windows and Ubuntu for that commit before merge.
The initial repository inspection found no main-branch protection or rulesets;
the documented merge discipline is not claimed to be technically enforced.

#17 remains open: app-owned Google credentials and standalone Notion authorization
are not available. [calendar-proof.md](calendar-proof.md) gives setup steps and
an explicitly pending evidence matrix. No live calendar CRUD, course-color,
shared-calendar identity, or closed-terminal reminder proof is claimed. Sprint 1
cannot close until that gate is resolved.
