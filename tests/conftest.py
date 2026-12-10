"""Reset process-wide state that the app configures at startup."""

import pytest

from syllabus_app import logs, paths


@pytest.fixture(autouse=True)
def isolated_process_state():
    paths.use_data_directory(None)
    yield
    paths.use_data_directory(None)
    for handler in list(logs.LOGGER.handlers):
        if getattr(handler, logs._HANDLER_TAG, False):
            logs.LOGGER.removeHandler(handler)
            handler.close()
    logs.LOGGER.propagate = True
