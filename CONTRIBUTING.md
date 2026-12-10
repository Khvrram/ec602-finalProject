# Development and review

Track work on the [GitHub board](https://github.com/Khvrram/ec602-finalProject/issues/11).
Project-authored executable code is Python; behavior follows [SPEC.md](SPEC.md).

## Check and commit

After [installation](docs/installation.md), add the development tools once
(automatic setup installs only what students need), then run the gate:

```text
uv sync --locked
uv run --locked --no-sync python scripts/check.py
```

The gate runs pytest (300 s limit per test), `ruff check`, `ty check`, `uv lock --check`
and Git whitespace checks; Git steps are skipped in a ZIP download. It also works
with a plain virtual environment: `python scripts/check.py`. After automatic setup
the `uv` command is `.setup-venv/Scripts/uv.exe` (Windows) or `./.setup-venv/bin/uv`
(Mac); see the [development install](docs/installation.md#development-install).
Lint covers real defects only (unused or undefined names, syntax problems,
bug-prone patterns); `ruff format` is not enforced yet.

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
including a non-editable install, real OCR and automatic setup. It also round-trips a
secret through the native credential store (`SYLLABUS_REAL_KEYRING=1`; do not set this
on a machine whose saved logins you care about) and starts setup from Python 3.9
(`SETUP_BOOTSTRAP_PYTHON`). Pull requests are tested as merged with `main`.
