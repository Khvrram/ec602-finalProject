# Final delivery checklist

**Due December 10, 2026, 11:59 p.m. Boston time.** Email the repository link to
`jbc@bu.edu`; put an accessible video link in `REPORT.md`. Video limit: **six minutes**;
no in-class demo. [Course instructions](https://curl.bu.edu/ec602/fall2026/assignments/project),
last checked December 9.

## Remaining work

- [ ] [#49 — Exam review and sync discoverable](https://github.com/Khvrram/ec602-finalProject/issues/49): still open. The current app has a **Save and confirm** choice for dated proposals and a **Review suggested work** entry with a pending count, but nobody has checked the issue's acceptance list against the app and closed it. Owner or reviewer: verify, then close it or disclose what remains.
- [ ] [#52–#127 — December 10 audit](https://github.com/Khvrram/ec602-finalProject/issues/52): 76 issues. At the last update of this file, 12 pull requests ([#128–#139](https://github.com/Khvrram/ec602-finalProject/pulls?q=is%3Apr+is%3Amerged+128..139)) were merged, 69 of the 76 issues were closed and 7 were open: [#82](https://github.com/Khvrram/ec602-finalProject/issues/82) (owner-only, below) and six fixable ones ([#99](https://github.com/Khvrram/ec602-finalProject/issues/99), [#107](https://github.com/Khvrram/ec602-finalProject/issues/107), [#116](https://github.com/Khvrram/ec602-finalProject/issues/116), [#118](https://github.com/Khvrram/ec602-finalProject/issues/118), [#125](https://github.com/Khvrram/ec602-finalProject/issues/125), [#126](https://github.com/Khvrram/ec602-finalProject/issues/126)). Recheck the [issue list](https://github.com/Khvrram/ec602-finalProject/issues?q=is%3Aissue+label%3Aaudit) before recording and disclose anything still open. The author has not yet reviewed the audit-fix changes; they were written and checked by AI agents.
- [ ] [#82 — Owner-only follow-ups](https://github.com/Khvrram/ec602-finalProject/issues/82): **only the author can do these**: the demo video; native Mac and outside-student trials; branch protection (today "merge after four green jobs" is a convention, not an enforced rule); the original course PDF that remains in public Git history (the author has declined rewriting history; acknowledge it and confirm the course permits publishing the file); per-ticket AI-use rows in the [AI log](AI_LOG.md); a LICENSE and the commit-identity decision.
- [ ] [#40 — Parsing limits](https://github.com/Khvrram/ec602-finalProject/issues/40): fix/retest misleading or omitted proposals; disclose unresolved limits.
- [ ] [#7 — Mac acceptance](https://github.com/Khvrram/ec602-finalProject/issues/7): observe install/OCR, OAuth, saved Keychain login, closed-terminal reminder and cleanup.
- [ ] [#8 — Student feedback](https://github.com/Khvrram/ec602-finalProject/issues/8): identify an outside student, observe the [trial](student-trial.md), record feedback and retest blockers. One Mac student can cover both trials.
- [ ] [#9 — Report](https://github.com/Khvrram/ec602-finalProject/issues/9): add actual outcomes, unfinished work and video link; verify 2–3 page layout.
- [ ] [#10 — Demo and submission](https://github.com/Khvrram/ec602-finalProject/issues/10): record the [demo](demo.md), check access/playback, submit and retain the receipt.

Use [review/CI gates](../CONTRIBUTING.md) for changes. The deadline still applies
if acceptance work remains incomplete; report that accurately.

## Final delivery record

| Field | Status |
| --- | --- |
| Demonstrated commit and exact-head CI | Pending: record the full SHA and its four green jobs (a recent `main` run passed, but the demo commit must be rechecked) |
| Final report/video links and duration | Not done: video not recorded; no link exists |
| Mac acceptance (#7) | Not performed |
| Outside-student trial (#8) | Not performed; no student identified |
| Playback/access and demo-event cleanup | Not done |
| Submission timestamp and receipt | Not submitted |

## Reference: course requirements

<details>
<summary>Requirements and prior submissions</summary>

- Solo permission, proposal and checkpoint submission are owner-confirmed; the
  teammate placeholder was resolved by the professor's solo approval.
- The proposal named only “a student”; identify the actual participant in #8.
- SPEC and code share the initial commit, which does not prove their original writing order.
- The repository has package installation, annotations, pytest/type checks,
  README instructions and a manual. CI checks Windows and both Mac architectures.
- The report needs delivered/unfinished work, two design decisions, contributions,
  AI use/checks/rejections and a concrete AI mistake.
- The narrated video must show app use, tests running and actual code explained.
- The repository is public; if made private, invite `jbcarruthers`. The video must
  open from the instructor's BU account.
- Native platform trials are project acceptance gates, not extra course-rubric items.

</details>

<details>
<summary>Submission email draft — not sent</summary>

Replace the commit and report's video placeholder, then verify access before sending.

```text
To: jbc@bu.edu
Subject: EC602 final project — Syllabus to Calendar — Khurram Valiyev

Professor Carruthers,

My Track 2 project is https://github.com/Khvrram/ec602-finalProject
REPORT.md contains the report and demonstration video link.
Demonstrated commit: [full SHA]
The report records completed work and remaining limitations.

Khurram Valiyev
```

</details>
