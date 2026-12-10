"""Document-level month/day order for slash dates like 10/7 (#135)."""

from syllabus_app.domain import Page, new_id
from syllabus_app.extraction import extract


def slash(*pages: str, ocr: bool = False, uncertain: tuple[str, ...] = ()):
    return extract([Page(text, ocr, uncertain=uncertain) for text in pages], new_id(), new_id(), 2026, term="Fall")


def test_month_day_order_is_inferred_from_an_unambiguous_date_elsewhere_in_the_document() -> None:
    third, fourth = slash("Homework 3 due 9/25", "Homework 4 due 10/7").items
    assert (third.day, fourth.day) == ("2026-09-25", "2026-10-07")
    assert fourth.date_status == "needs_review"
    assert any("Month/day order inferred from 9/25 on page 1" in w and "confirm" in w for w in fourth.warnings)
    assert not any("inferred" in w for w in third.warnings)


def test_provenance_names_the_page_that_showed_the_order() -> None:
    result = slash("Welcome to the course", "Homework 3 due 9/25", "Homework 4 due 10/7")
    assert any("inferred from 9/25 on page 2" in w for w in result.items[-1].warnings)


def test_day_month_documents_are_read_day_first_with_visible_provenance() -> None:
    first, second = slash("Homework 3 due 25/9", "Homework 4 due 10/7").items
    assert (first.day, second.day) == ("2026-09-25", "2026-07-10")
    assert any("Day/month order inferred from 25/9 on page 1" in w for w in second.warnings)


def test_documents_with_both_orders_keep_ambiguous_dates_unresolved() -> None:
    result = slash("HW 3 due 9/25", "HW 4 due 25/9", "HW 5 due 10/7")
    five = next(i for i in result.items if i.title == "HW 5")
    assert five.day is None and five.date_status == "needs_date"
    assert "Ambiguous month/day order" in five.warnings


def test_documents_without_evidence_keep_ambiguous_dates_unresolved() -> None:
    result = slash("HW 5 due 10/7", "HW 6 due 12/1")
    assert [i.day for i in result.items] == [None, None]
    assert all("Ambiguous month/day order" in i.warnings for i in result.items)


def test_inferred_order_keeps_year_provenance_and_explicit_years() -> None:
    _, january, explicit = slash("HW 1 due 9/25", "HW 2 due 1/12", "HW 3 due 10/7/2026").items
    assert january.day == "2027-01-12" and any("Year 2027 proposed" in w for w in january.warnings)
    assert explicit.day == "2026-10-07" and any("Month/day order inferred" in w for w in explicit.warnings)


def test_a_weekday_that_disagrees_with_the_inferred_date_is_flagged() -> None:
    _, tuesday = slash("HW 1 due 9/25", "HW 2 due Mon 10/6").items
    assert tuesday.day == "2026-10-06" and any("weekday" in w for w in tuesday.warnings)


def test_impossible_dates_and_low_confidence_ocr_are_not_evidence() -> None:
    assert slash("HW 1 due 2/30", "HW 2 due 10/7").items[-1].day is None
    unsure = slash("HW 1 due 9/25", "HW 2 due 10/7", ocr=True, uncertain=("HW 1 due 9/25",))
    assert [i.day for i in unsure.items if i.title == "HW 2"] == [None]
