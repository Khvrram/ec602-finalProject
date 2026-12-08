# AI-use log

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
