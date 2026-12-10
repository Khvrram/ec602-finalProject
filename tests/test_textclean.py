"""Shared line clean-up used before extraction (#55)."""

import pytest

from syllabus_app.textclean import (
    clean_lines,
    clean_ocr_title,
    is_noise_title,
    is_print_metadata,
    split_sentences,
    strip_markup,
)


def test_print_stamps_are_metadata() -> None:
    assert is_print_metadata("12/9/26, 8:00 PM")
    assert is_print_metadata("Printed 12/07/2026 21:43")
    assert is_print_metadata("Page 1 of 4")
    assert not is_print_metadata("Quiz 1 due 12/9/26, 8:00 PM")
    assert clean_lines("12/9/26, 8:00 PM  Syllabus for HUM2051") == ["Syllabus for HUM2051"]


@pytest.mark.parametrize(
    "raw,clean",
    [
        ("**Quiz 1** due _Oct 5_", "Quiz 1 due Oct 5"),
        ("[HW1](https://x.edu/hw1) due Oct 5", "HW1 due Oct 5"),
        ("See https://example.edu/quiz/2026-10-05 now", "See now"),
    ],
)
def test_markup_and_urls_are_removed(raw: str, clean: str) -> None:
    assert " ".join(strip_markup(raw).split()) == clean


def test_sentences_do_not_split_on_abbreviations() -> None:
    assert split_sentences("Midterm Wed. Oct 21, 2026. Final Tues. Dec 15.") == [
        "Midterm Wed. Oct 21, 2026.",
        "Final Tues. Dec 15.",
    ]


def test_columns_become_gutters_and_leaders_vanish() -> None:
    assert clean_lines("Final Exam ........ Dec 15, 2026") == ["Final Exam | Dec 15, 2026"]
    assert clean_lines("Quiz 1      Oct 5") == ["Quiz 1 | Oct 5"]


@pytest.mark.parametrize(
    "raw,boxes,clean",
    [
        ("RttP wWwes on : ons", ("wWwes on : ons",), "RttP"),
        ("Beowulf bod.asp), Essay", (), "Beowulf, Essay"),
        ("Romans see classics.mit.edu/Virgil/aeneid.html today", (), "Romans see today"),
        ("class)", (), ""),
        ("Essay topic (draft for", (), "Essay topic"),
        ("Book X Sessions", ("X",), "Book X Sessions"),  # a one-letter box could be a real numeral
    ],
)
def test_ocr_titles_lose_low_confidence_boxes_urls_and_torn_brackets(raw, boxes, clean) -> None:
    assert clean_ocr_title(raw, boxes) == clean


@pytest.mark.parametrize(
    "title,noise",
    [
        ("", True),
        ("ab", True),
        (": | X", True),
        ("RttP", False),
        ("Introduction to Course Concepts", False),
    ],
)
def test_noise_titles_have_too_little_readable_text(title: str, noise: bool) -> None:
    assert is_noise_title(title) is noise
