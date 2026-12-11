# Syllabus Calendar — Final Report

**Khurram Valiyev · EC602 · December 10, 2026**

**Demo video:** https://youtu.be/SGtS4OsP1qw

## What I did

At the start of every semester I copy each class, assignment and exam from the
syllabi into Google Calendar by hand. Syllabus Calendar does that for me. It is
a Python terminal app that runs on Windows 11 and macOS. It has a full-screen
interface built with Textual and a numbered `--plain` mode that does the same things.

What it does:

- **Imports a syllabus.** It reads PDF, text or Markdown. Scanned pages go through
  local OCR. It finds deadlines, exams and weekly class times, and it shows each
  suggestion with the page and line it came from.
- **Makes me review everything.** Nothing goes to Google until I confirm it. I can
  fix a title, date, time, importance or reminder; keep or discard a suggestion; or
  add work by hand. Work with no date yet stays in a "Needs dates" list.
- **Builds the class schedule.** After I confirm the semester start and end dates,
  the days and times, and any cancelled days, it generates every class meeting.
  I see the full list before saving it.
- **Syncs to Google Calendar.** It signs in with Google's desktop OAuth flow and
  stores the token in the operating system's credential store. Before it sends
  anything it shows a preview of every create, update and delete. Each course gets
  its own color.
- **Cleans up.** I can remove a whole course, or everything before a chosen date,
  from both the app and Google.

The data is stored in SQLite. Setup is one command, `python setup_app.py --launch`.
It creates an isolated environment with uv and walks through course and Google setup.

**Testing.**

- About 1,370 automated tests run through `scripts/check.py`. They include tests that
  drive the real interface with Textual's test pilot. The script also runs ruff, the
  `ty` type checker and a coverage floor of 87%.
- GitHub Actions runs all of this on four jobs: Windows with Python 3.13 and 3.14,
  and macOS on Apple Silicon and on Intel. `main` cannot be merged into unless all
  four pass.
- I synced to a real Google calendar and checked that events, colors and reminders
  appeared correctly. I also checked that a lost reply from Google followed by a
  restart did not create a duplicate event.
- A second student installed and ran the app on a Mac.
- I reviewed the relevant code, files and behavior myself and found no remaining problems.

## What is left undone

- **Extraction is rule-based and only handles English.** It worked on my syllabi and
  on a large set of synthetic test PDFs. That does not prove it will read every
  syllabus correctly, which is why the review step is required.
- **Sync goes one way.** The app sends changes to Google. If an event is edited
  in Google, the app stops and asks me what to do instead of overwriting the edit.
  It does not pull changes from Google back into the app.
- **The Google sign-in is in testing mode.** Only accounts I add as test users can
  sign in. Publishing it would need Google's verification process.
- **Small known issues are deferred.** They are listed in
  [#168](https://github.com/Khvrram/ec602-finalProject/issues/168) and
  [#107](https://github.com/Khvrram/ec602-finalProject/issues/107). Examples: "Submit
  Lab 3 report by Friday" is not recognized as a deadline; long questions get cut off
  in a 60×20 terminal; some keyboard shortcuts behave differently in the macOS Terminal.
- **A syllabus PDF is still in the git history.** It was committed early and later
  removed. I chose not to rewrite the history.

## Two design decisions

### 1. How to find deadlines in a syllabus

**Choices:**

1. Send the syllabus to an LLM and ask it for the dates.
2. Use a general date-finding library.
3. Write my own rules for how syllabi are laid out, and require a human to review
   every result.

**I chose option 3.** An LLM would recognize more kinds of wording. But it needs an
API key and a network connection, it costs money per syllabus, and when it is
wrong it is confidently wrong. A plain date finder picks up holidays, office hours
and print timestamps as if they were deadlines. With my own rules, every suggestion
shows the exact line it came from. When a date is ambiguous the app leaves it blank
instead of guessing. The cost is that the app misses some wordings. I accepted that
because the review step catches misses, and a missed deadline that I can see is
better than a wrong one that ends up silently in my calendar.

### 2. How to avoid duplicate or overwritten events when syncing

**Choices:**

1. Store data in JSON files, and find an event again by matching its title.
2. Use SQLite, and save each event's ID and planned change *before* calling Google.

**I chose option 2.** Title matching breaks when I rename an assignment. It also
creates duplicates when Google creates an event but the reply is lost, for example
because of a network timeout. Because the app saves the event ID first, a retry
after a timeout or crash reuses the same ID, so Google never gets the same event
twice. The app also remembers each event's version. If someone edits the event in
Google, the app notices before overwriting and asks me instead. SQLite transactions
mean a crash never leaves half-saved work. The cost is more code for recovering
interrupted syncs. The tests cover that code with a fake Google provider, so these
failures can be reproduced without touching a real calendar.

## AI log

I used AI coding tools throughout, and the app itself does not call any AI.

| Tool | What I used it for |
| --- | --- |
| OpenAI Codex | Writing most of the code, tests and documentation from my requirements; debugging; GitHub issues |
| Claude Code | A full audit on December 10: code review, test runs on real and synthetic PDFs, live tests on a separate test calendar. It filed one issue per problem (#52–#127 and #135–#163) and fixed them in pull requests #128–#171, each with a regression test |

What I did myself:

- chose the scope (Python, terminal, Google Calendar, Windows and Mac)
- provided the syllabi and edge cases
- set up the Google Cloud project and OAuth
- tested sync and reminders on my own calendar
- recorded the demo
- reviewed the code and behavior

The full log, with every correction, is in [docs/AI_LOG.md](docs/AI_LOG.md).

### Where the AI was wrong

When I set up Google sign-in, the app asks for the credentials file that Google
gives you, a `.json` file. I pressed **Browse** to pick it, and the file picker
showed only PDF, text and Markdown files. My `.json` file did not appear, so I
couldn't select it.

The AI had written one file picker for importing syllabi and reused it for the
credentials prompt without changing which file types it shows. The automated tests
didn't catch it: they typed the path in directly and never opened Browse at that
step. I found it only by going through setup myself the way a new user would. It
was fixed in [#171](https://github.com/Khvrram/ec602-finalProject/pull/171). Each
prompt now says which file types it wants, so the credentials step shows only
`.json` files. A new test opens Browse at that exact step and selects the file.

This bug is why I don't treat passing tests as proof. A test only checks the path
it was written to check.

## What each member did

I am the only member of this project, and the instructor approved working alone.
The AI tools wrote much of the code. I ran the project: I decided what to build,
broke it into tickets, checked every result and sent work back when it was wrong.

**Planning and tickets.** I set the project up as a GitHub project board with
sprints and quality gates ([#11](https://github.com/Khvrram/ec602-finalProject/issues/11)).
I wrote the tickets for each feature: deadline extraction, the review menu, sync without
duplicates, Google sign-in, reminders, course colors, courses without a syllabus,
one-command setup and clearing events by date (#1–#17, #30–#35). I gave those tickets
to the AI tools to work on. They expanded each one into a detailed plan, code and
tests. I then checked the result against what I had asked for.

**Finding problems.** Using the app myself is how most of the real problems surfaced.
I turned each one into a ticket:

- Adding and editing exams in the numbered prompts was too awkward. That led to the
  full interactive interface
  ([#47](https://github.com/Khvrram/ec602-finalProject/issues/47)).
- It wasn't clear where to review exams or how to sync
  ([#49](https://github.com/Khvrram/ec602-finalProject/issues/49)).
- Deleting a syllabus left its suggestions behind, and reviewed classes could disappear
  ([#50](https://github.com/Khvrram/ec602-finalProject/issues/50)).
- My first test reminder never arrived. I kept that failure on record until I had seen
  a reminder actually arrive.
- Browse hid the Google credentials file
  ([#171](https://github.com/Khvrram/ec602-finalProject/pull/171)).

I also asked for the stress test with more than 200 syllabus PDFs and for the
December 10 audit. The stress test ran locally, and its PDFs were not committed, so its
results cannot be regenerated from the repository. I set the rules for both runs: live tests could only use a separate test
calendar, and my real data was never touched. I went through what they found and
decided what to fix and what to leave
([#168](https://github.com/Khvrram/ec602-finalProject/issues/168)). I also made the
calls the tools could not make for me, such as working alone, choosing Google over
Notion, and keeping the git history as it is.

**Setup, testing and delivery.** I set up the Google Cloud project, OAuth and test
users. I tested sync and reminders on my own calendar and reviewed the code, files
and behavior myself. I recorded and narrated the demo. I also arranged for a second
student to install and run the app on a Mac, which they did.
