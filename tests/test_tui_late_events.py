"""Events that arrive after the screen is gone (e.g. after Ctrl+Q during a slow import) must be harmless."""

import asyncio

from syllabus_app.tui import CalendarApp, Context, Output, Question
from test_tui import quit_app, wait_prompt, workspace


def test_output_context_resize_and_reply_after_shutdown_do_not_raise(tmp_path):
    workspace(tmp_path)

    async def journey():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(100, 36)) as pilot:
            await wait_prompt(app, pilot, home=True)
            request = app.active_request
            assert request is not None
            await quit_app(app, pilot)
        # The widgets are gone now; the worker's last messages may still be delivered.
        app.output(Output("late line"))
        app.context(Context("sidebar", "status"))
        app.reflow_output()
        app.reply(request, None)
        assert app.output_lines[-1] == "late line"
        await app.question(Question(request))
    asyncio.run(journey())


def test_late_events_with_screen_removed_while_running(tmp_path):
    workspace(tmp_path)

    async def journey():
        app = CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(100, 36)) as pilot:
            await wait_prompt(app, pilot, home=True)
            for widget in list(app.screen.children):
                await widget.remove()
            app.output(Output("late"))
            app.context(Context("a", "b"))
            app.reflow_output()
            assert app.active_request is not None
            app.reply(app.active_request, None)
            await pilot.press("ctrl+q")
            for _ in range(100):
                if app.session_finished.is_set():
                    break
                await pilot.pause(0.01)
    asyncio.run(journey())
