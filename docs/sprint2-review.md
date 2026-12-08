# Sprint 2 review and acceptance

Scope: #3, #4, #5, #13 and #15. The local exit gate uses a deterministic provider
fake; production Google integration is #6 and final integrated acceptance is #7.
Google was not contacted during this sprint's local acceptance runs.

## Design review

- Keep the original date-mention command compatible. New work extraction is pure
  and conservative; it separates exam/assignment candidates from document noise.
- Frozen typed records validate dates, time representations, state and identifiers.
  Course color, importance, tags and completion remain independent fields.
- SQLite schema version 1 stores sources, a review inbox, items, per-target mappings
  and settings. Transactions protect merges and provenance. Optimistic revisions
  reject stale edits and stale sync previews.
- Imports never write to a calendar or overwrite saved items. Content hashes
  recognize renamed repeats. Changed sources produce proposals; users choose new,
  merge while keeping local fields, merge proposed dates, or discard. Absence from
  a later source is never deletion. Manual corrections retain original evidence.
- A provider protocol separates local rules from external effects. The coordinator
  saves IDs and pending operations before writes, compares remote ownership/version,
  reconciles uncertain outcomes and retains per-target histories. Simulation uses
  its own service namespace, so its mappings cannot be mistaken for Google data.
- The terminal owns prompts and exact-target previews. Source strings are displayed
  without control characters. Back/EOF/cancel cannot confirm or transmit changes.

## Automated checks

Run `uv sync --locked`, then
`uv run --locked --no-sync python scripts/check.py`.

The final local pass on Windows passed **114 tests**, project-wide type
checking and Git whitespace checks. Tests cover existing reader/OAuth/proof behavior
plus work filtering, source evidence, uncertainty, all-day/point-time mapping, DST
gaps/folds, no-file/restart/later-date journeys, manual corrections, metadata/color
retention, conflicts, stale saves, menu cancellation and invalid input, canonical
target selection, retry/partial success, external edits, ownership protection and
explicit deletion. Additional review regressions cover proposal correction before
merge, OCR exceptions, date-first/pipe tables, conflicting end times, preserved
editing defaults, reminder bounds, interrupted writes and revoked-access retries.
`uv build --wheel` passed, and the built wheel's terminal module/`--help` loaded
under Python isolated mode. This is packaging smoke evidence, not a claim of the
fresh-machine/platform validation owned by #7. Exact-head Windows/macOS CI is a
separate merge gate recorded in the linked PR and tickets.

## Manual acceptance

The reproducible source/local journey command is:

```text
uv run --locked --no-sync python scripts/verify_local_workflow.py "path/to/ec602_syl.pdf" "path/to/course2.pdf" "path/to/course-information-f26(1).pdf"
```

Executed on Windows on 2026-12-08, with a fresh run after the final parser review
fixes. File hashes/routes matched before extraction was compared with the independent
labels. Both EC602 website PDFs used OCR; each yielded the same midterm
(October 20) and final (December 15, 15:00–17:00) with page-2 evidence. EC719 uses
selectable text and yielded Homework sets, Project presentation and Project
final report, all undated. All page-2 evidence and explicit times matched. The two
EC602 versions retained two work identities and both source histories; identical
re-imports produced no candidates. Class dates, headers, navigation, print dates,
page counters and reference years did not become work items.

The no-syllabus journey passed: save an undated manual item with tags/importance/
done/reminder preference, reopen the store, override course color, paste a later
date, merge onto the same identity, confirm, and preview the canonical simulated
primary target. The retry extension was then executed separately: lose a reply
after the simulated create succeeds, reopen the store, reconcile the saved pending
operation to the same remote ID, observe one event, and observe no further changes.
Invalid PDF and empty-text imports returned failures with no saved candidates;
the PDF reader's expected `EOF marker not found` diagnostic was visible for the
deliberately invalid fixture.

Direct Windows terminal trials used `uv run --locked --no-sync syllabus-calendar
--simulate --data-dir <local-trial-folder>`. Observed: invalid menu input reprompted;
a no-file course and Needs date item survived quitting/restarting; source evidence
was visible during a later-announcement merge; cancelling partway through a title
edit preserved the original title. Important/tags/done were saved, a primary-target
Sync was first cancelled, then accepted, and repeat Sync showed no changes. A later
restart retained the item. Changing Tomato to Blueberry returned it to review;
marking not done preserved importance, and a confirmed Sync preview showed UPDATE,
the new color, revised tags and restored 60-minute reminder on the same simulated
event. Re-importing the identical announcement retained those changes and produced
no pending proposals. The weekly list included the item in December 7–14.

## Separate second diff review

After the first complete suite and manual scenarios, Codex read the entire proposed
diff, including new files, and then separately reviewed the corrections. No second
person or independent-agent review is claimed. Findings corrected before commit:

- Final-exam rows with the date before the title lost that date, and pipe-separated
  work rows were skipped along with navigation. Keep date-first rows and let work
  rules filter navigation; regression fixtures cover both table layouts.
- Duplicate filtering omitted end time/raw ambiguous dates, hiding conflicting
  proposals. Retain both conflicts; exact repeated rows still deduplicate.
- OCR engine-specific failures could escape the recoverable input boundary. Catch
  the installed reader/engine exceptions and prove that failures save no source.
- Confirmation could defer reminder/date-conversion failures until Sync. Validate
  the complete representation before approval and report date-range overflow.
- Tag editing defaulted existing importance/done flags to false; preserve their
  defaults and reprompt invalid reminder/tag input. Display the actual reminder
  choice and readable event fields in confirmation/Sync instead of raw mappings.
- Candidate correction was only available after accepting a draft. Add correction
  in the inbox before merge, with original evidence and manual provenance retained
  atomically. Test stale corrections and transactional rollback.
- Retain concrete values in initial manual evidence, validate source fingerprints,
  and exclude generated build output from source control/type discovery.

The final 114-test/type/diff pass includes these fixes. The real-PDF extraction
rerun, direct terminal trial, lost-response acceptance extension and wheel smoke
check also passed. No credentials, private source PDFs, databases or build output
are included in the proposed commit. Commit/PR/CI references are recorded in GitHub
after the passing local gates; tickets are not closed before the merge gate.

## Remaining boundaries

The ordinary app launches local review. `--simulate` explicitly enables a local
calendar fake; it sends no real notifications and never claims a Google connection.
The standalone Sprint 1 Google proof remains available separately. Sprint 3 owns
the production adapter/connection UI and reminder delivery; #14 owns the full
planning acceptance. Current local weekly actions and stored reminder choices are
covered, but are not evidence of production notification delivery. Native macOS
live login/reminder testing and Intel Mac installation/OCR remain #7. ICS fallback,
student feedback, final documentation/demo and delivery remain in their sprints.
