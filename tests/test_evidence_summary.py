"""Review evidence is one plain sentence per proposal (#111); the import summary has counts and hints (#112)."""

from contextlib import closing
from pathlib import Path

import pytest

from plain import Pick, run_plain
from syllabus_app.application import import_text
from syllabus_app.domain import Course, Page
from syllabus_app.evidence_text import evidence_sentence
from syllabus_app.store import Store
from syllabus_app.terminal import Terminal
from test_tui import choose, wait_prompt, workspace
from test_tui_actions import drive, open_store, said

TWO_EXAMS = "Midterm Exam: October 20, 2026 Final exam December 15, 2026 at 3pm"
TRIAL = Path(__file__).parent.parent / "examples" / "student-trial.txt"


@pytest.fixture
def local(tmp_path: Path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        yield store, course


@pytest.mark.parametrize(
    "context,title,expected",
    [
        (TWO_EXAMS, "Midterm Exam", "Midterm Exam: October 20, 2026"),
        (TWO_EXAMS, "Final exam", "Final exam December 15, 2026 at 3pm"),
        ("Oct 20 Midterm; Dec 15 Final exam", "Final exam", "Dec 15 Final exam"),
        (
            "Welcome to the course. Homework 4 due Oct 7. Office hours are Tuesday.",
            "Homework 4",
            "Homework 4 due Oct 7.",
        ),
        ("Project outline date TBA.", "Project outline", "Project outline date TBA."),
        ("", "Anything", ""),
    ],
)
def test_evidence_is_the_clause_that_holds_the_title_and_date(context, title, expected):
    assert evidence_sentence(context, title) == expected


def test_long_text_is_shortened_to_one_line():
    sentence = evidence_sentence("Quiz one is due Oct 7 " + "and so on " * 40, "Quiz")
    assert len(sentence) <= 150 and sentence.endswith("…")


def shown(store, title, details=False):
    out: list[str] = []
    item = next(i for i in store.candidates(store.courses()[0].id) if i.title == title)
    Terminal(store, read=lambda _: "", write=out.append).show(item, details=details)
    return "\n".join(out)


def test_review_shows_only_the_matching_sentence_by_default(local):
    store, course = local
    import_text(store, course, TWO_EXAMS)
    midterm = shown(store, "Midterm exam")
    assert 'Found "Midterm Exam: October 20, 2026" in the pasted text.' in midterm
    assert "Final exam" not in midterm and "SHA-256" not in midterm
    full = shown(store, "Midterm exam", details=True)
    assert "SHA-256" in full and "Midterm Exam: October 20, 2026" in full


def test_trial_file_proposals_each_show_their_own_sentence(local):
    store, course = local
    import_text(store, course, TRIAL.read_text(encoding="utf-8"), "student-trial.txt")
    alpha = shown(store, "Assignment Alpha")
    assert 'Found "Assignment Alpha due December 15, 2026 at 17:00." on page 1 of student-trial.txt.' in alpha
    assert "Final exam" not in alpha and "Project outline" not in alpha


def test_the_interface_review_shows_the_same_evidence_sentence(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        import_text(store, course, TWO_EXAMS)

    async def journey(app, pilot):
        await choose(app, pilot, "Review suggested")
        request = await wait_prompt(app, pilot, "Proposal 1 of 2")
        index = next(i for i, option in enumerate(request.prompt.options) if "Midterm" in option)
        await choose(app, pilot, request.prompt.options[index].split(" |")[0])
        await wait_prompt(app, pilot, "Review this proposal")
        assert said(app, 'Found "Midterm Exam: October 20, 2026" in the pasted text.')
        assert not said(app, "SHA-256")
        await pilot.press("escape")

    drive(tmp_path, journey)


def paste_text(store, *lines):
    return run_plain(store, [Pick("Import / Add work"), Pick("Paste"), *lines, ".", Pick("Quit")])


def test_summary_reports_pages_read_and_stays_consistent_with_the_items(local):
    store, course = local
    out = paste_text(store, "Quiz 1 due Oct 5, 2026", "Project outline date TBA.")
    assert "Read 1 page. 2 pending work suggestions (1 with a date, 1 missing a date)." in out
    assert "No exact dated deadlines" not in out


def test_summary_counts_scanned_pages(local, tmp_path, monkeypatch):
    store, course = local
    path = tmp_path / "scan.pdf"
    path.write_bytes(b"%PDF-1.4 placeholder")
    pages = [
        Page("Syllabus text with a lot of words to read and nothing else here"),
        Page("Quiz 1 due Oct 5, 2026", True),
        Page("Midterm Oct 20, 2026", True),
    ]
    monkeypatch.setattr("syllabus_app.application.read_file", lambda p, progress=None: pages)
    out = run_plain(store, [Pick("Import / Add work"), Pick("PDF or UTF-8"), str(path), Pick("Quit")])
    assert "Read 3 pages (2 by OCR)." in out


@pytest.mark.parametrize(
    "text",
    [
        "Examen final: 15 de diciembre de 2026",
        "Fecha de entrega: 3 de octubre. La tarea es para el lunes y el examen es de la unidad dos.",
        "Prüfung am 15. Dezember 2026 und die Hausarbeit ist nicht später als der Termin der Übung",
    ],
)
def test_non_english_text_gets_a_hint_instead_of_silence(local, text):
    store, _ = local
    out = paste_text(store, text)
    assert "does not look like English" in out and "Add its deadlines by hand" in out


@pytest.mark.parametrize(
    "text",
    [
        "Final exam December 15, 2026",
        "Project outline date TBA.",
        "Welcome to the course. The final exam will be held on December 15, 2026 in the main hall.",
        "Quiz 1 due Oct 5, 2026",
    ],
)
def test_english_text_gets_no_language_hint(local, text):
    store, _ = local
    assert "does not look like English" not in paste_text(store, text)


def test_example_lines_and_other_skipped_lines_are_one_count_in_the_summary(local):
    store, course = local
    text = "Example: Homework 9 due Oct 9, 2026\nSee Dec 3 for the Reading Lab.\nQuiz 1 due Oct 5, 2026"
    source = import_text(store, course, text)
    counts = [w for w in source.warnings if "were skipped" in w]
    assert len(counts) <= 1, source.warnings  # one line, one number: examples are not counted a second time
    out: list[str] = []
    Terminal(store, read=lambda _: "", write=out.append).show_import(source)
    assert "".join(out).count("skipped because") == len(counts)
