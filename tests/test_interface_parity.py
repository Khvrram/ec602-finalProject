"""The two interfaces apply the same rules: removed work is never a match, duplicates are asked about (#159, #162)."""

from plain import Pick, run_plain
from syllabus_app.application import add_manual, import_text
from syllabus_app.domain import revise
from test_tui import choose, fill, wait_prompt, workspace
from test_tui_actions import drive, open_store, said

PROPOSAL = "Midterm 1 on December 16, 2026 at 18:00."


def removed_twin(store, course):
    twin = add_manual(store, course, "Exam 1", "2026-12-15", "17:00", kind="exam", reviewed=True)
    store.save_item(revise(twin, review_status="removed"), twin.revision)
    import_text(store, course, PROPOSAL)


def test_tui_ignores_removed_work_when_matching_a_proposal(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        removed_twin(store, course)

    async def journey(app, pilot):
        await choose(app, pilot, "Review suggested")
        await wait_prompt(app, pilot, "choose one to review")
        await pilot.press("enter")
        request = await wait_prompt(app, pilot, "Review this proposal")
        assert request.prompt.options[0] == "Suggested — keep as a new draft"
        assert any(option.startswith("Save and confirm") for option in request.prompt.options)
        assert not said(app, "match is ambiguous")

    drive(tmp_path, journey)


def test_plain_ignores_removed_work_when_matching_a_proposal(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        removed_twin(store, course)
        out = run_plain(
            store,
            [Pick("Review"), Pick("Import proposals"), Pick("Midterm"), Pick("Keep and confirm"), "", Pick("Quit")],
        )
    assert "Possible existing match" not in out and "Saved and confirmed" in out


def test_tui_custom_edit_asks_before_creating_a_duplicate(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        add_manual(store, course, "Exam 1", "2026-12-15", "17:00", kind="exam", reviewed=True)
        other = add_manual(store, course, "Exam 2", "2026-12-16", "09:00", kind="exam", reviewed=True)

    async def journey(app, pilot):
        await choose(app, pilot, "My work")
        await wait_prompt(app, pilot, "Choose work to view")
        await choose(app, pilot, "Exam 2")
        await wait_prompt(app, pilot, "Work actions")
        await choose(app, pilot, "Custom / fix")
        await wait_prompt(app, pilot, "Edit work")
        await fill(app, pilot, title="Exam 1", day="2026-12-15", start="17:00", end="")
        request = await wait_prompt(app, pilot, "Save a second copy")
        assert request.prompt.selected == 1  # Enter keeps the existing item
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Saved work already exists with this title, date and time")
        assert said(app, "Not saved — the existing item was kept.")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert store.item(other.id).title == "Exam 2" and len(store.items()) == 2


def test_tui_custom_proposal_asks_before_creating_a_duplicate(tmp_path):
    course = workspace(tmp_path)
    with open_store(tmp_path) as store:
        add_manual(store, course, "Exam 1", "2026-12-15", "17:00", kind="exam", reviewed=True)
        import_text(store, course, "Final exam December 20, 2026")

    async def journey(app, pilot):
        await choose(app, pilot, "Review suggested")
        await wait_prompt(app, pilot, "choose one to review")
        await pilot.press("enter")
        await wait_prompt(app, pilot, "Review this proposal")
        await choose(app, pilot, "Custom / fix")
        await wait_prompt(app, pilot, "Save this imported work")
        await choose(app, pilot, "Edit and save as a separate item")
        await wait_prompt(app, pilot, "Review imported work")
        await fill(app, pilot, title="Exam 1", day="2026-12-15", start="17:00", end="")
        await wait_prompt(app, pilot, "Save a second copy")
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Not saved — the existing item was kept.")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert len(store.items()) == 1 and len(store.candidates(course.id)) == 1
