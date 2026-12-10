# AI assistance

Khurram Valiyev is the sole member. Code implementation and documentation creation were Codex-assisted, including test design, debugging, source inspection and GitHub tracking. Khurram supplied requirements and source documents, made scope decisions, authorized Google access and reported notification observations. The application itself does not use an LLM.

## Checks and corrections

- **Type-check discovery:** Codex initially configured `include = ["."]`. The command printed success but warned that no Python files were found. Output inspection caught this; `**/*.py` and a deliberately invalid nested function verified real discovery.
- **PDF assumptions:** the EC602 website printouts lacked selectable text. Empty extraction and rendered-page inspection led to local OCR and reviewed source labels.
- **Notifications:** an initial reminder was missed. A later trial with Calendar open in Alerts mode demonstrated delivery after Python exited; saved API settings alone were not accepted as evidence.
- **Course instructions:** checking the authenticated course page caught the revised deadline/video limit and the need to show tests running and explain actual code in the demo.
- **Rejected choices:** inferred deadlines and office-hour calendar entries require correction rather than automatic acceptance. A dependency downgrade was rejected in favor of the documented Intel build. Unneeded prototype clients and repeated sprint journals were retired after production coverage review.
- **Agent student trial:** a fresh-use agent found dropped “date to be announced” work, duplicate proposals across text/OCR pages and a raw error for invalid reminders. Failing regression cases preceded the fixes; source evidence and unresolved dates were preserved. This [agent trial](https://github.com/Khvrram/ec602-finalProject/issues/37) is supplemental testing, not outside-student feedback or observed notification delivery.
- **Synthetic PDF stress test:** Codex authored 222 specimens with a frozen expectation file. The [benchmark](https://github.com/Khvrram/ec602-finalProject/issues/39) exposed a dropped class-weekday proposal at a section boundary; regressions preceded its fix. Exploratory parsing limits are recorded separately from passing checks.

Generated changes were checked with pytest, type checks, installed-package/OCR probes, source comparisons, manual journeys and a second diff review before commit. Exact-head Windows/macOS CI is a merge gate. Codex's second pass is not an independent human review; native Mac and outside-student observations remain pending.

Detailed history is in the [pull requests](https://github.com/Khvrram/ec602-finalProject/pulls?q=is%3Apr+is%3Aclosed) and [archived review records](https://github.com/Khvrram/ec602-finalProject/tree/df77f32ad49eb5e353c753394f9a55b08af52bf2/docs). Current delivery gaps are in [the checklist](delivery.md).
