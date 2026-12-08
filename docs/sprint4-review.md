# Sprint 4 validation and trial preparation

Scope: [#7](https://github.com/Khvrram/ec602-finalProject/issues/7) and
[#8](https://github.com/Khvrram/ec602-finalProject/issues/8). Sprint 4 remains
**open**: no real Mac or outside student is currently available. Automated Mac
checks and an agent's Windows trial do not satisfy those human acceptance gates.

## Validation matrix

| Requirement | Evidence / result | Remaining gate |
| --- | --- | --- |
| Windows installation and terminal paths | Windows 11 x64, Python 3.13.15: clean locked wheel install, installed CLI outside checkout, spaced/Unicode workspace, restart; PR CI passed | None for the demonstrated Windows scenario |
| Real OCR | Generated image-only PDF recognized by actual RapidOCR/ONNX models; independent exam date/time expectation; installed probe passed in all four CI jobs | Native Mac source-file trial remains separate |
| Three supplied PDFs | Real OCR/text routes and independent labels match; details below | Native Mac source-file trial when available |
| Review and organization | Preserve IDs, importance, tags, completion and reminders across repeat/renamed imports; confirm, reopen, colors, weekly review and simulated send pass | None for the demonstrated Windows scenario |
| No syllabus / incomplete source | Undated manual item survives restart; later announcement merges into the same item; only confirmed dated work can Sync | Outside-student understanding of this flow |
| Google integration | Primary-calendar production trial and injected lost-reply recovery; see live observations below | Native Mac authorization and reminder observation |
| Edge/failure handling | 156 tests cover partial batches, retries, target/account switching, conflicts, protected events, time zones, removed work and invalid input | Primary is the only writable live calendar; target switching covered with fakes |
| macOS installation / OCR | macOS 15 ARM and Intel CI passed real installed-package OCR on the reviewed head | Real Mac authorization/Keychain/reminder trial |
| Outside-student trial | [Guide](student-trial.md), [synthetic sample](../examples/student-trial.txt), [blank form](student-trial-results.md) prepared | Recruit, observe, record feedback, fix/retest blockers |

[PR #25](https://github.com/Khvrram/ec602-finalProject/pull/25) merged after
[all four jobs](https://github.com/Khvrram/ec602-finalProject/actions/runs/48151266095)
passed for reviewed head `467082bdf99f81d27fa21e481bc2bc3b1404885c`.
[Main CI](https://github.com/Khvrram/ec602-finalProject/actions/runs/48152402882)
also passed for merge `e40ea2b1a3cc985922d0a04cd07ac97ea17c6819`.
These completed checks do not close the human acceptance gates.

## Input-by-input results, December 8, 2026

`scripts/verify_local_workflow.py` reads the actual local inputs and checks the
independent [reference labels](../tests/fixtures/reference_sources.json).

| Input | Actual route | Reviewed result |
| --- | --- | --- |
| ec602_syl.pdf | Three OCR pages | Midterm October 20, 2026, all-day pending explicit time; final December 15, 2026, 15:00–17:00, America/New_York |
| course2.pdf | Three OCR pages | Same two exams; explicit merge retains their IDs and saved organization, with both versions as evidence |
| course-information-f26(1).pdf | Four text pages | Homework sets, Project presentation and Project final report stay undated; no calendar date invented |

Both EC602 inputs keep exactly two exams together, not four. A byte-identical
renamed file and repeat import preserve the source identity and saved edits.
All five items retain importance/tags/reminder preferences through reload. The
two dated exams can be confirmed and sent; the three EC719 items remain Needs
dates. Weekly review shows the final exam in its selected week. Done midterm
work has no reminder. Invalid PDF and empty text inputs fail distinctly.

The no-syllabus acceptance uses a separate temporary workspace. It covers later
date merge, retained organization, restart, an uncertain send, restart/retry
against the same remote identity, then an empty repeat preview. These script
writes are simulated; they do not prove notification delivery.

## Platform design and installation checks

The repository defaults to Python 3.13. Intel Mac uses ONNX Runtime 1.23.2, the
latest published Intel wheel identified during validation; newer runtime wheels
target Apple Silicon. The domain module now defers annotations so its class
factory return types also work on Python 3.13. Windows and ARM Mac retain the
current ONNX Runtime. No application feature was removed for Intel support.

Current cryptography has no Intel Mac wheel, so Intel builds it with Rust,
OpenSSL and Apple's Command Line Tools. An attempted older wheel had known
advisories and was removed before commit. The final locked dependency audit
reported no known vulnerabilities on December 8; that is a dated audit, not a
future guarantee. See [installation](installation.md) for prerequisites.

`scripts/verify_install.py` builds the package and installs locked dependencies
into a temporary environment with `uv pip`. Its isolated interpreter must import
from that environment. The probe checks real PDF OCR, independently expected
date/time, review, SQLite reload, simulated Sync, course color/reminder values,
weekly review, ICS and the installed terminal entrypoint. It uses no accounts.
CI runs this alongside the full pytest/type/diff checks on Windows 3.13/3.14 and
macOS 15 ARM/Intel 3.13. Actual OS/Python/runtime versions are printed in CI logs.

## Live Google observations

The Windows production client reused the existing Desktop OAuth authorization in
the native credential store. An isolated acceptance database imported the three
original PDFs, reviewed the two exams and preserved the three undated EC719
items. Test courses were prefixed `S4TEST-`. A separate no-syllabus test item
received an explicit later date and a one-minute reminder before confirmation.
Only three private/free app-owned events were sent to the primary calendar.

The first successful Google create deliberately lost its local reply. The other
two creates completed. After reopening SQLite, Sync recovered the first mapping
with its original remote ID; another Sync proposed no writes. This is a controlled
transport fault around real Google writes, not an observed Google outage.

Calendar visibly showed the EC602 final on December 15 at 15:00–17:00 in Blueberry,
and the no-syllabus trial on December 8 at 15:12–15:27 in Basil. Its details showed
Important, Not done, the trial tag, private/free settings and a one-minute alarm.
The trial process had exited before the planned 15:11 Eastern notification.
The matching JavaScript alert and event-specific reminder banner were directly
observed at approximately **15:12 Eastern**, and dismissed by 15:12:18. Exact
arrival was not instrumented; early checks showed no dialog. This demonstrates
delivery with the terminal closed, not an exact on-time delivery guarantee.
Google Calendar remained open in the signed-in in-app browser; no app timer or
background worker was running. It is not native Mac notification evidence.

Production Sync then removed only the three recorded app-owned events. Read-back
confirmed all three absent, repeat cleanup proposed no further writes, and the
visible current week no longer contained the trial event. Calendar-wide settings
and unrelated event ID/version snapshots from October 1 through January 1 were
unchanged. The account exposes two calendars but only the primary is writable;
additional target/account switching remains covered by the automated fakes.

## Review and open acceptance

All authored executable project code remains Python. Dependency/platform work is
separate from course/domain/provider behavior; production state and credentials
are not migrated or copied. The installation probe exercises the packaged build
rather than relying on source-tree imports. Real PDFs, account identifiers,
tokens and private raw transcripts stay outside Git.

Local validation includes the complete suite and type checks, installed-package
probe, reference PDFs, documentation link/example review and a public-function
annotation audit (no missing public argument/return annotations). The complete
156-test suite and type checks passed on Windows Python 3.13.15 and 3.14.6. A
fresh local clone with the proposed patch also passed the documented constrained
`uv pip install .` route and the installed-package workflow outside the checkout.

A separate second pass reviewed the complete code/configuration/documentation
change and dependency resolution before commit. It checked isolation of test
workspaces, preservation of the main user database, conditional Intel dependencies,
source/installed import boundaries, explicit pending human evidence, and trial
cleanup instructions. The sample was actually extracted: two dated items and
one Needs date item. The guide now refreshes a nearly elapsed reminder before
the first Sync. This is another review by the same agent, not an independent
reviewer. The PR records the
exact checked head and CI run; partial work references #7/#8 without closing them.

To finish Sprint 4: run [the Mac checklist](student-trial.md#additional-native-mac-acceptance-for-7)
on real hardware, recruit an outside student for the prepared protocol, and
resolve/retest any blocking findings. Neither ticket nor the milestone is complete
until those observations exist. Final report/demo/delivery remain Sprint 5.
