"""Application logging — a rotating file next to the executable.

Logs go to `financas.log` in `get_app_dir()` (the .exe folder in a frozen build,
the working directory in dev). Rotation keeps disk use bounded: 5 MB per file,
3 old files retained. Structured, machine-greppable lines for observability.
"""

import logging
from logging.handlers import RotatingFileHandler

from db.session import get_app_dir

LOG_FILENAME = "financas.log"
MAX_BYTES = 5 * 1024 * 1024  # 5 MB per docs/arquitetura.md §3
BACKUP_COUNT = 3
_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def configure_logging(level: int = logging.INFO) -> None:
    """Attach a RotatingFileHandler (5 MB × 3) to the root logger.

    Idempotent: if a RotatingFileHandler is already attached (e.g. a second
    call during tests or a re-entrant startup) it is left untouched so handlers
    do not stack and duplicate every line.

    Example:
        >>> configure_logging()  # doctest: +SKIP
    """
    root = logging.getLogger()
    root.setLevel(level)
    if _has_rotating_handler(root):
        return

    handler = RotatingFileHandler(
        filename=get_app_dir() / LOG_FILENAME,
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter(_LOG_FORMAT))
    root.addHandler(handler)


def _has_rotating_handler(logger: logging.Logger) -> bool:
    return any(isinstance(h, RotatingFileHandler) for h in logger.handlers)
