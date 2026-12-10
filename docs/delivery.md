# Final delivery checklist

**Due December 10, 2026, 11:59 p.m. Boston time.** Email the repository link to
`jbc@bu.edu`; put an accessible video link in `REPORT.md`. Video limit: **six minutes**;
no in-class demo. [Course instructions](https://curl.bu.edu/ec602/fall2026/assignments/project),
last checked December 9.

## Remaining work

- [ ] [#49 — Exam review and sync discoverable](https://github.com/Khvrram/ec602-finalProject/issues/49): still open. The current app has a **Save and confirm** choice for dated proposals and a **Review suggested work** entry with a pending count, but nobody has checked the issue's acceptance list against the app and closed it. Owner or reviewer: verify, then close it or disclose what remains.
- [ ] [Audit issues (label `audit`)](https://github.com/Khvrram/ec602-finalProject/issues?q=is%3Aissue+label%3Aaudit): the December 10 audit filed #52–#127; a final re-audit added #135–#136 and #142–#163. The fixes are pull requests #128–#141 and #164–#167, written and checked by AI agents; **the author has not yet reviewed them**. As of December 10, 2026 (`main` at `78e962b`), three audit issues were open: [#82](https://github.com/Khvrram/ec602-finalProject/issues/82) (owner-only, below), [#107](https://github.com/Khvrram/ec602-finalProject/issues/107) (the macOS Terminal keyboard check, owner follow-up) and [#168](https://github.com/Khvrram/ec602-finalProject/issues/168) (low-severity polish that was deliberately left, with reasons). Regenerate with `gh issue list --label audit --state open` and `gh pr list --state merged --limit 100`, and disclose anything still open before recording.
- [ ] [#82 — Owner-only follow-ups](https://github.com/Khvrram/ec602-finalProject/issues/82): **only the author can do these**: the demo video; native Mac and outside-student trials; the macOS Terminal keyboard check ([#107](https://github.com/Khvrram/ec602-finalProject/issues/107)); the original course PDF that remains in public Git history (the author has declined rewriting history; acknowledge it and confirm the course permits publishing the file); reviewing the AI-written audit fixes; per-ticket AI-use rows in the [AI log](AI_LOG.md); a LICENSE and the commit-identity decision. Branch protection, formerly on this list, is now enabled on `main`: four required checks, branch must be up to date, administrators included (verify under Settings > Branches, or with `gh api repos/Khvrram/ec602-finalProject/branches/main/protection`).
- [x] [#40 — Parsing limits](https://github.com/Khvrram/ec602-finalProject/issues/40): the listed gaps were fixed in [#138](https://github.com/Khvrram/ec602-finalProject/pull/138) and the issue is closed. Limits deliberately left are in [#168](https://github.com/Khvrram/ec602-finalProject/issues/168); disclose them in the report and demo.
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
| Branch protection on `main` | Enabled (four required checks, up to date, administrators included) |
| Author's review of the AI-written audit fixes | Pending |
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
