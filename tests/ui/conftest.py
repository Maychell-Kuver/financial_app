"""UI test fixtures.

The ui viewmodels need a migrated database plus a `session_factory` (the
viewmodels own the commit via a unit of work and so receive a factory, not a
single session). Those db fixtures (`db_url`, `migrated_engine`,
`session_factory`, `session`) are shared from `tests/conftest.py`; only the
Qt-specific fixture lives here.
"""

import pytest


@pytest.fixture(scope="session")
def qt_app() -> "object":
    """Return the single QApplication for the headless Qt view tests.

    Qt requires exactly one QApplication per process. The tests run under the
    offscreen platform (set QT_QPA_PLATFORM=offscreen), so no display is needed.
    Guarded against double-construction via ``QApplication.instance()`` so the
    fixture is safe whatever order the view tests run in.
    """
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    return app
