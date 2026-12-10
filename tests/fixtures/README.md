# Reference inputs

`reference_sources.json` contains hashes, page routes and independently reviewed
labels for three private PDFs covering two courses. Originals stay outside Git.

- `scripts/verify_samples.py`: source identity and text/OCR routes.
- `scripts/verify_local_workflow.py`: extraction, reviewed merging and no-syllabus workflow.

Tests use synthetic inputs; the installation probe also exercises real OCR.
