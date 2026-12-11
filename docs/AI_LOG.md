# AI assistance

Khurram Valiyev is the sole member. Code, documentation, tests, debugging and
GitHub tracking were Codex-assisted. Khurram supplied requirements/documents,
made scope decisions, authorized Google access and reported notification results.
The application itself does not use an LLM.

## Corrections and verification

| Finding | Correction or evidence |
| --- | --- |
| Type checker reported success with no files | Replaced `include = ["."]` with `**/*.py`; a deliberate nested error verified discovery |
| Website PDFs lacked selectable text | Added local OCR and checked labels against rendered pages |
| First reminder was missed | Retained the failure; later observed a browser alert with Python closed |
| Agent trial found three defects | Reproduced and fixed dropped undated work, duplicate proposals and invalid-reminder messaging in [#37](https://github.com/Khvrram/ec602-finalProject/issues/37) |
| Synthetic PDF exposed another omission | Fixed class days lost at a section boundary; other parsing limits remain in [#40](https://github.com/Khvrram/ec602-finalProject/issues/40) |
| Numbered prompts made exams difficult to add/edit | Added an interactive interface, shared work form and suggested merges in [#47](https://github.com/Khvrram/ec602-finalProject/issues/47); exercised keyboard/mouse workflows in simulation |
| Deleted work left import suggestions visible; reviewed lectures disappeared | Added source removal and class-schedule recovery in [#50](https://github.com/Khvrram/ec602-finalProject/issues/50); validated local persistence and simulated cleanup |
| Dec 10 audit by Claude Code agents ([#52](https://github.com/Khvrram/ec602-finalProject/issues/52)–[#127](https://github.com/Khvrram/ec602-finalProject/issues/127), then a final re-audit, #135–#136 and #142–#163) from code review, real and adversarial PDF extraction runs, live Google Calendar tests on a test calendar and TUI/plain action matrices. It found defects earlier Codex-assisted work and its tests missed, including silent no-op confirmations, lost deadlines, a practice mode that opened the real workspace, and an unreproducible report | Fix pull requests [#128](https://github.com/Khvrram/ec602-finalProject/pull/128)–[#141](https://github.com/Khvrram/ec602-finalProject/pull/141) and #164–#167, each with a regression test and a run of the affected path. As of December 10, 2026 the open audit issues were #82, #107 and #168 (`gh issue list --label audit --state open` regenerates this). The author has since reviewed the fixes. Report claims were reworded to what the repository reproduces ([#114](https://github.com/Khvrram/ec602-finalProject/issues/114)) |
| Overstated claims: author-written labels called "independently reviewed"; stress totals no repository file reproduces | Reworded in the report and fixture README; local-run numbers are labelled as such |

Changes receive tests, type checks, relevant workflow checks and a second diff review
before commit; exact-head CI gates merging. Codex review and simulation are not
human trials. Pinning `cryptography` to an older release to avoid the Intel source
build was rejected (known advisories); CI reuses the runner's build tools instead,
and setup documents rustup for Rust. A second student has since run the app on a Mac,
and the author reviewed the code and behavior.

## Reference

[AI log and concrete AI mistake](../REPORT.md#ai-log) ·
[Review/writing rules](../CONTRIBUTING.md) ·
[Detailed PR evidence](https://github.com/Khvrram/ec602-finalProject/pulls?q=is%3Apr+is%3Aclosed)
