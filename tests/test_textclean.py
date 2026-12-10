"""Shared line clean-up used before extraction (#55)."""

import pytest

from syllabus_app.textclean import clean_lines, is_print_metadata, split_sentences, strip_markup


def test_print_stamps_are_metadata() -> None:
    assert is_print_metadata("12/9/26, 8:00 PM")
    assert is_print_metadata("Printed 12/07/2026 21:43")
    assert is_print_metadata("Page 1 of 4")
    assert not is_print_metadata("Quiz 1 due 12/9/26, 8:00 PM")
    assert clean_lines("12/9/26, 8:00 PM  Syllabus for HUM2051") == ["Syllabus for HUM2051"]


@pytest.mark.parametrize("raw,clean", [
    ("**Quiz 1** due _Oct 5_", "Quiz 1 due Oct 5"),
    ("[HW1](https://x.edu/hw1) due Oct 5", "HW1 due Oct 5"),
    ("See https://example.edu/quiz/2026-10-05 now", "See now"),
])
def test_markup_and_urls_are_removed(raw: str, clean: str) -> None:
    assert " ".join(strip_markup(raw).split()) == clean


def test_sentences_do_not_split_on_abbreviations() -> None:
    assert split_sentences("Midterm Wed. Oct 21, 2026. Final Tues. Dec 15.") == [
        "Midterm Wed. Oct 21, 2026.", "Final Tues. Dec 15."]


def test_columns_become_gutters_and_leaders_vanish() -> None:
    assert clean_lines("Final Exam ........ Dec 15, 2026") == ["Final Exam | Dec 15, 2026"]
    assert clean_lines("Quiz 1      Oct 5") == ["Quiz 1 | Oct 5"]
