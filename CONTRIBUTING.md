# Development and review

Track work on the [GitHub board](https://github.com/Khvrram/ec602-finalProject/issues/11).
Project-authored executable code is Python; behavior follows [SPEC.md](SPEC.md).

## Check and commit

After [installation](docs/installation.md), run:

```text
uv run --locked --no-sync python scripts/check.py
```

This runs pytest, project-wide type checks and Git whitespace checks. Auto setup
provides a [local uv command](docs/installation.md#development-install).

1. Test changed behavior and failure cases. For docs, check links, examples and accuracy.
2. Use the affected workflow, review the complete diff a second time, and fix/retest findings.
3. Inspect staged files; exclude credentials and original course PDFs. Commit only after checks pass.
4. Open a ticket-linked PR with actual results and remaining limits. Update the [AI-use log](docs/AI_LOG.md) when relevant.
5. Merge only after all four Windows/macOS CI jobs pass for that exact head. Close only completed acceptance criteria; simulation cannot replace human/device trials.

## Documentation style

Lead with the purpose and required steps. Use short, direct sentences. Keep
necessary constraints beside the action; put optional background in a final
**Reference** section or collapsed details. Explain each topic in one place and
link to it. Keep execution history in issues/PRs. Avoid repeated feature lists,
test-input catalogs and claims unsupported by observed results.

## Reference: packaging checks

For installation or packaging changes, also run:

```text
uv run --locked --no-sync python scripts/verify_install.py
uv run --locked --no-sync python scripts/verify_setup.py
```

CI runs these on Windows Python 3.13/3.14 and macOS 15 ARM/Intel Python 3.13,
including a non-editable install, real OCR and automatic setup.
