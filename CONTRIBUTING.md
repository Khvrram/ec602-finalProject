# Development and review

Use the [GitHub tracker](https://github.com/Khvrram/ec602-finalProject/issues/11) and its sprint milestones. Tie work to a ticket; record decisions, blockers, test results and review findings there. Sprints are flexible. Tickets stay unassigned until the team chooses owners.

## One check command

From a fresh checkout with Python 3.14 and uv:

```text
uv sync --locked
uv run --locked --no-sync python scripts/check.py
```

The script runs the complete `tests/` suite, `ty check` across the project, a working-tree whitespace check, and the current commit's whitespace check. It stops on failure. GitHub Actions runs the same command on Windows and macOS for every PR and pushes to main. PR checks explicitly check out the proposed head commit; CI uses the committed lockfile. Windows and macOS are the only support targets; the current macOS runner is Apple Silicon. A CI pass does not establish Intel Mac compatibility or live account/notification behavior.

Add tests anywhere under `tests/`, including nested directories. Source PDFs and live accounts are unnecessary for automated checks. Generate small synthetic PDFs and replace external effects with fakes; separately record real OCR/account evidence where required.

No new formatter/linter is imposed in this sprint. Match surrounding style; type, behavior and diff checks are the automated gates. If adopted later, configure and lock the formatter and add it to this shared command.

## Before a commit

1. Review the design against the ticket and `SPEC.md`: all project-authored executable code is Python, with focused responsibilities, typed state, explicit boundaries and useful failure handling. This includes provider authorization, proof clients, tests, and helper scripts.
2. Add meaningful behavioral tests for relevant edge/failure cases, using independent expected results.
3. Run the checks and the ticket's manual scenario. Record observations; a mock is not a live provider test.
4. Make a separate second pass over the entire proposed diff. Inspect data loss, invalid input, time zones, retries and secrets as relevant. Fix findings and rerun affected checks.
5. Inspect staged files. Include new files in the diff review (`git add --intent-to-add <reviewed-paths>` can help). Commit a cohesive passing change on a feature branch.

## Before merge and closure

Push the reviewed commit and open a PR with evidence. GitHub CI runs after pushing, so it is a merge gate rather than a pre-commit check. Review the exact head commit and rerun checks after corrections. Use `Closes #N` only for complete tickets; partial work uses `Refs #N`.

At Sprint 1's initial inspection, main had no branch protection and the repository had no rulesets. This is a team workflow, not a claim of enforced protected merging. Recheck settings before asserting otherwise; this work makes no administrative policy change.

Documentation changes need example/link/consistency review, not artificial tests. Explain non-applicable checks. Keep the AI-use log current. A sprint closes only after its tickets and demonstrated exit gate are complete.
