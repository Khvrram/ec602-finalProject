# Development and review

Track work on the [GitHub board](https://github.com/Khvrram/ec602-finalProject/issues/11).
Project-authored executable code is Python; behavior follows [SPEC.md](SPEC.md).

## Check and commit

After [installation](docs/installation.md), add the development tools
(automatic setup installs only what students need), then run the gate:

```text
uv sync --locked
uv run --locked --no-sync python scripts/check.py
```

`setup_app.py` runs `uv sync --locked --no-dev` every time it is started without `--launch`, which removes the
development tools again. After running it (for example to test setup), rerun `uv sync --locked` before the gate,
or use `uv run --locked python scripts/check.py` (without `--no-sync`), which restores them itself. `setup_app.py --launch`
does not touch the environment.

**If `uv` is "not recognized"**, automatic setup installed its own copy inside the project: write
`.setup-venv/Scripts/uv.exe` (Windows) or `./.setup-venv/bin/uv` (Mac) wherever these commands say `uv`
(see the [development install](docs/installation.md#development-install)). After the one-time
`sync`, the project's Python runs the gate without `uv` on `PATH`:
`.venv/Scripts/python.exe scripts/check.py` (Windows) or `./.venv/bin/python scripts/check.py` (Mac).
A plain virtual environment with the development tools works the same way: `python scripts/check.py`.

The gate runs pytest with coverage (120 s limit per test; the run fails below 87% line and branch
coverage; the tests include the documentation link and anchor
check in `tests/test_docs.py`), `ruff check`, `ruff format --check`, `ty check`, `uv lock --check` (when `uv` is found) and Git
whitespace checks; Git steps are skipped in a ZIP download. The suite takes a few minutes because it
runs real OCR. Lint covers real defects only (unused or undefined names, syntax problems,
bug-prone patterns). Run `ruff format` before committing; the one-time reformat commit is listed in
`.git-blame-ignore-revs` (use `git config blame.ignoreRevsFile .git-blame-ignore-revs`).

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
test-input catalogs and claims unsupported by observed results. Do not write counts
(tests, issues, specimens) that the repository cannot regenerate; link to the board or CI instead.

Where shared facts live (link to them, do not copy them):

| Fact | Home |
| --- | --- |
| Supported computers, Python version, internet/disk needs, Intel Mac tools | [installation prerequisites](docs/installation.md#prerequisites) |
| Reminder defaults and limits, class semester-length limit, which prompts default to No | [manual](USER_MANUAL.md) |
| Where the Google login is stored, token expiry, the unverified-app screen | [Google setup](docs/google-calendar.md) |
| Terms (draft, Needs review, target calendar, Sync preview...) | [glossary](docs/first-session.md#glossary) |
| Delivery status and what only the owner can do | [delivery checklist](docs/delivery.md) |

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
