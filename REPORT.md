# Syllabus to Calendar

**Khurram Valiyev · EC602 · December 10, 2026**

**Demo video:** not yet recorded; its link will be added here
([#82](https://github.com/Khvrram/ec602-finalProject/issues/82)). Native Mac and
outside-student acceptance have not been performed; see the
[delivery record](docs/delivery.md#final-delivery-record).

## Problem and delivered behavior

Coursework arrives through syllabi, saved websites and later announcements; some
courses provide no advance schedule. This Python terminal app turns those sources
into reviewed deadlines and Google Calendar events. It targets Windows 11 x64 and
macOS 15+ on Apple Silicon/Intel, using Python 3.13. Google is the only integration.

One setup command installs an isolated environment and guides course/Google setup.
Students confirm a course year and time zone, then import PDF or UTF-8 text, paste
announcements, or add work manually. Pages without readable text use local OCR.
Proposals retain source/version/page evidence. Students correct, keep, discard or
merge them. Undated work stays in Needs dates and can receive a date later without
losing its identity. Importing alone never sends an event.

Class sessions have a separate review flow. Dated class schedules take priority;
labeled weekly times provide a fallback. Students confirm semester bounds, weekday
codes, times and cancellations, inspect every generated session, then save the batch.
Office hours are excluded by context. New sources do not overwrite saved sessions.

Work supports importance, tags, completion and reminders. Courses receive persistent
colors with manual overrides; Google's palette can repeat. SQLite preserves work
and sync history. Weekly review separates deadlines, undated work and sync failures;
past classes are not overdue tasks. A typed date-cutoff command clears app-created
events, verifies deletion and keeps local work. ICS provides a secondary snapshot export.

Desktop OAuth stores refresh tokens in the operating system's credential store
([details](docs/google-calendar.md#where-your-login-is-stored)).
Students select a writable calendar, confirm dated work and approve a Sync preview.
Edits require renewed confirmation. Done removes alarms on the next approved Sync
([reminder rules](USER_MANUAL.md#reminders)). Google handles delivery after Python
exits, subject to Calendar client settings.

## Two design decisions

**1. Local extraction with explicit review.** A general date finder can mistake
holidays, office hours and print timestamps for coursework. An LLM might recognize
more wording, but adds a service dependency and uncertain inferences. English rules
instead create typed proposals with visible evidence. Recognized ambiguous or
missing dates stay unresolved; class generation requires reviewed bounds. The cost
is lower recall and incomplete language support. The stress test found omissions
and misleading proposals, so review gates are necessary but do not establish
extraction accuracy. Manual correction and later input remain part of the workflow.

**2. SQLite transactions and durable sync identities.** JSON files are simple but
make atomic changes across sources, tasks and pending writes harder. Blind creates
or title matching risk duplicates after a timeout or rename. SQLite transactions
preserve IDs, revisions and account/calendar mappings. Before a remote write, the
app saves the operation and event ID; retries read that identity to reconcile lost
replies. ETags detect remote edits before overwrite. The cost is explicit recovery
state and conflict handling. Target changes preserve earlier events, and background
two-way sync is outside scope. Injected providers and clocks make these failures
reproducible without touching real calendars.

## Validation and limits

Synthetic tests, run by `scripts/check.py` and CI, cover dates, source changes,
restarts, DST, review cancellation, lost replies, partial batches, remote conflicts,
the HTTP layer against a fake session, native credential-store selection and real OCR
of a generated image-only PDF. Source labels for two courses across three private
PDFs ([reference inputs](tests/fixtures/README.md)) were written by the author and
reviewed with Codex; that is not independent review. The PDFs stay outside Git, so
that check cannot be rerun from a clone.

An earlier local [PDF stress test](https://github.com/Khvrram/ec602-finalProject/issues/39)
used 222 specimens and six invalid-file companions. One class-weekday omission was
fixed; the corpus then passed 183 predefined behavior checks, six invalid-file checks
and 22 terminal journeys in simulation. The corpus, manifest and harness were not
committed, so these figures come from that local run and cannot be regenerated from
the repository. The wrapped/relative-deadline, time-zone-wording, table and lab-session
gaps tracked in [#40](https://github.com/Khvrram/ec602-finalProject/issues/40) were fixed in
[#138](https://github.com/Khvrram/ec602-finalProject/pull/138) and the issue is closed. Limits that
were deliberately left are listed in [#168](https://github.com/Khvrram/ec602-finalProject/issues/168);
passing selected checks does not imply every syllabus is supported.

**December 10 audit.** A code review, extraction runs on the real PDFs and on a
large adversarial synthetic PDF, live Google Calendar tests on a dedicated test
calendar, and action matrices through both the interactive and numbered interfaces
filed one issue per finding, labelled `audit`: [#52](https://github.com/Khvrram/ec602-finalProject/issues/52)–[#127](https://github.com/Khvrram/ec602-finalProject/issues/127)
in the first pass, then a final re-audit added #135–#136 and #142–#163.
They include extraction that loses or misreads deadlines, confirmation prompts whose
Enter default silently discarded the action, sync and cleanup edge cases, small-terminal
layout, red CI on the Intel Mac job, and documentation gaps. The fixes are the pull requests
[#128](https://github.com/Khvrram/ec602-finalProject/pull/128)–[#141](https://github.com/Khvrram/ec602-finalProject/pull/141)
and #164–#167, each with regression tests and a run of the affected path. As of December 10, 2026
(`main` at `78e962b`), the audit issues still open were the owner-only
[#82](https://github.com/Khvrram/ec602-finalProject/issues/82), the macOS Terminal keyboard check
[#107](https://github.com/Khvrram/ec602-finalProject/issues/107) and the deliberately deferred polish list
[#168](https://github.com/Khvrram/ec602-finalProject/issues/168). Current numbers come from
`gh issue list --label audit --state open` and `gh pr list --state merged`; the issue tracker, not this
report, shows what remains. These fixes have had AI review only: the author's own review of them is pending.
The audit's PDFs and live runs are likewise not in the repository, and the fixes improve the extractor without
establishing its accuracy on unseen syllabi.

[CI](https://github.com/Khvrram/ec602-finalProject/actions/workflows/checks.yml)
checks Windows Python 3.13/3.14 and macOS 15 ARM/Intel Python 3.13 on the result of
merging each pull request with `main`; branch protection on `main` now requires those four checks,
an up-to-date branch and applies to administrators. The checks run tests with a coverage floor, lint, format and
type checks, a lock-file check, a
non-editable install with real OCR, automatic setup, setup started from Python 3.9
and a native credential-store round trip. Mac CI does not establish native OAuth,
Keychain login with a real account or notification acceptance.

A Windows production trial sent three controlled events to the primary calendar.
A lost create reply was recovered after restart with the same event ID; repeated
Sync proposed no writes. Colors and times were visible. With Python closed and
Calendar open, an alert was observed around 15:12 Eastern on December 8 for a
planned 15:11 reminder. This establishes delivery, not precise timing. Cleanup
removed owned events while unrelated event/version snapshots and calendar settings
remained unchanged. [Trial evidence](https://github.com/Khvrram/ec602-finalProject/blob/df77f32ad49eb5e353c753394f9a55b08af52bf2/docs/sprint4-review.md)
retains the observations and limits.

## Contributions and AI use

Khurram Valiyev is the sole member, with instructor approval. The author supplied documents
and edge cases, chose the Python/terminal/Google/platform scope, specified features,
completed consent and reported notification observations. Code, documentation, tests,
debugging and GitHub tracking were Codex-assisted. The December 10 audit and its
fix pull requests were produced by Claude Code agents under the author's authorization; the author's
own review of those changes is pending. Second review passes by an AI are not
independent human reviews; the application itself does not call an LLM.

Two concrete AI mistakes. First, the type checker was configured with
`include = ["."]`; it reported success while warning that it found no Python
files. Inspection caught this; `**/*.py` and a deliberate nested type error verified
discovery. Second, earlier text called author-written source labels "independently
reviewed" and quoted stress-test totals that no file in the repository could
reproduce; the audit caught both and this report now states what is and is not
reproducible. Generated changes are checked with tests, type checks, source comparisons,
installation probes and manual journeys. For the Intel Mac CI hang, pinning
`cryptography` to an older release with Intel wheels was rejected because that release
has known security advisories; the job instead reuses the runner's preinstalled
build tools. The [AI-use log](docs/AI_LOG.md) links further corrections.

The outside student is not yet identified; no feedback is claimed. Native Mac
login/reminder observations, the final recording and the submission have not been
done; [#82](https://github.com/Khvrram/ec602-finalProject/issues/82) tracks them.
