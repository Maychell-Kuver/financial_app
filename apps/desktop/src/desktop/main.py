"""App entrypoint — the target of the `financas` console script.

Startup order matters:
    1. configure_logging  — so any failure in the next steps is recorded;
    2. bootstrap_database — migrate and seed before the UI reads anything;
    3. QApplication + MainWindow + event loop.

`main()` returns the Qt event loop's exit code so the process exits with it.
"""

import logging
import sys

from PySide6.QtWidgets import QApplication

from desktop.bootstrap import bootstrap_database
from desktop.logging_setup import configure_logging
from desktop.window import MainWindow

_logger = logging.getLogger(__name__)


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
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
