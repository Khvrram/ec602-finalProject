"""Class-session evidence names the reviewed weekdays instead of showing Python indexes."""

from datetime import date
from uuid import uuid4

from syllabus_app.domain import Course, Page
from syllabus_app.meetings import expand_meetings, extract_meetings


def test_reviewed_weekdays_are_named_in_the_evidence():
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    proposal = extract_meetings([Page("Lecture: Monday and Wednesday 10:00-11:15 am", 1)], course.id, uuid4().hex, 2026)
    assert proposal is not None
    items = expand_meetings(proposal, course, (0, 2), "10:00", "11:15", date(2026, 9, 1), date(2026, 9, 14), set())
    assert items
    inference = items[0].evidence[-1].inference
    assert "weekdays Mon/Wed" in inference and "(0, 2)" not in inference
