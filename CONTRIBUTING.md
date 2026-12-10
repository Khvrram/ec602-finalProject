# Development and review

Track changes and remaining work on the [GitHub board](https://github.com/Khvrram/ec602-finalProject/issues/11). Keep design decisions, test results and review findings on the relevant issue or PR.

## Checks

With Python 3.13 and uv, follow the [installation prerequisites](docs/installation.md), then run:

```text
uv sync --locked
uv run --locked --no-sync python scripts/check.py
```

The shared command runs pytest, project-wide `ty check`, and working-tree/current-commit whitespace checks. CI checks the exact PR head on Windows Python 3.13/3.14 and macOS 15 ARM/Intel Python 3.13. It also runs these installation checks:

```text
uv run --locked --no-sync python scripts/verify_install.py
uv run --locked --no-sync python scripts/verify_setup.py
```

Run those locally for packaging/setup changes. They exercise a non-editable wheel, real OCR, saved terminal work, and fresh automatic setup. Ordinary tests use synthetic inputs and fake providers; real account/device observations belong on the ticket.

## Commit and merge

1. Check the design against [SPEC.md](SPEC.md). Project-authored executable code is Python. Keep parsing, state, storage, terminal prompts and provider effects separate.
2. Test the changed behavior and relevant failure cases with independently chosen expectations. Documentation changes need example/link review, not artificial tests.
3. Pass local checks and use the affected workflow. Make a second pass over the complete diff, including new files; fix findings and retest before committing.
4. Inspect staged files, commit a cohesive change, and open a linked PR with actual validation and review evidence. Include no credentials or original course PDFs.
5. Merge only after all four CI jobs pass for the reviewed head. Close tickets only when their acceptance criteria are met. Preparation and simulation cannot close live trials.

Match the surrounding style. Update current documentation and the concise [AI-use log](docs/AI_LOG.md); leave execution history in GitHub.
