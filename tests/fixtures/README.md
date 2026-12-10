# Reference inputs

`reference_sources.json` contains hashes, page routes and labels for three private
PDFs covering two courses. The author wrote the labels and Codex reviewed them; this
is not independent review. Originals stay outside Git, so these checks cannot be rerun
from a clone without the owner's PDFs.

- `scripts/verify_samples.py`: source identity and text/OCR routes.
- `scripts/verify_local_workflow.py`: extraction, reviewed merging and no-syllabus workflow.

Tests use synthetic inputs; the installation probe also exercises real OCR.

The 222-specimen stress corpus quoted in the report came from a local run whose
corpus and harness were not committed. Reproducible checks are the synthetic tests
(`scripts/check.py`), `scripts/verify_install.py`, `scripts/verify_setup.py` and
`scripts/rehearse_demo.py`.
