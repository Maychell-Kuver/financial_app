"""App entrypoint — the target of the `financas` console script.

Startup order matters:
    1. configure_logging  — so any failure in the next steps is recorded;
    2. bootstrap_database — migrate and seed before the UI reads anything;
    3. QApplication + MainWindow + event loop.

The window is ``ui.windows.MainWindow``; we build the ``db.session`` factory
here and inject it so the app and its tests share one wiring point.

`main()` returns the Qt event loop's exit code so the process exits with it.
"""

import logging
import sys

from PySide6.QtWidgets import QApplication
from sqlalchemy.orm import Session, sessionmaker

from db.session import create_db_engine, create_session_factory
from desktop.bootstrap import bootstrap_database
from desktop.logging_setup import configure_logging
from ui.appearance import apply_base_font
from ui.windows import MainWindow

_logger = logging.getLogger(__name__)


def _build_session_factory() -> sessionmaker[Session]:
    """Build the production session factory from the app database."""
    return create_session_factory(create_db_engine())


def main() -> int:
    """Start the application and run the Qt event loop until the window closes.

    Returns:
        The event loop's exit code (0 on normal quit).

    Example:
        >>> raise SystemExit(main())  # doctest: +SKIP
    """
    configure_logging()
    _logger.info("starting Finanças")
    bootstrap_database()

    app = QApplication(sys.argv)
    apply_base_font(app)  # before any window, so every widget inherits it
    window = MainWindow(session_factory=_build_session_factory())
    window.showMaximized()  # fills the usable screen area; not fullscreen
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
