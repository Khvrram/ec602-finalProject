# Reference inputs

`reference_sources.json` records hashes, page routes and independently reviewed work labels for three local PDFs. Two OCR-based EC602 website snapshots represent one course; EC719 has selectable text and undated work. Labels were checked against rendered pages. General class hours are not silently treated as an exam's explicit time.

The originals stay outside Git. `scripts/verify_samples.py` checks identities/routes; `scripts/verify_local_workflow.py` runs real extraction, source reconciliation and the no-syllabus journey against the labels. Automated tests use their own synthetic text/PDFs; the installation probe separately exercises actual OCR.
