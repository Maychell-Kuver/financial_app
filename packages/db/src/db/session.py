"""Engine, session factory, and app-directory resolution.

`get_app_dir()` is the single source of truth for where the database, log, and
(future) Excel backup live — next to financas.exe in the PyInstaller onedir
build, or the current working directory during development.

Every connection enables `PRAGMA foreign_keys = ON` so referential integrity is
enforced (SQLite leaves it off by default).
"""

import sys
from functools import lru_cache
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

DATABASE_FILENAME = "financas.db"


@lru_cache(maxsize=1)
def get_app_dir() -> Path:
    """Return the directory where runtime files live (db, log, Excel backup).

    In a PyInstaller build, `__file__` points inside `_internal/` (or a temp
    dir in onefile), so we use `sys.executable`'s folder instead: the folder
    that holds financas.exe in the onedir release. During development
    (`python`/`pytest`), `sys.frozen` is unset and we fall back to the current
    working directory.

    Example:
        >>> get_app_dir().is_dir()
        True
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path.cwd()


def get_database_path() -> Path:
    """Return the absolute path to `financas.db` inside the app directory."""
    return get_app_dir() / DATABASE_FILENAME


def _enable_foreign_keys(dbapi_connection, _connection_record) -> None:
    """Turn on SQLite foreign-key enforcement for a fresh DBAPI connection.

    SQLite disables FK checks per-connection by default; this listener runs the
    PRAGMA on every new connection so integrity is always enforced.
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.close()


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine wired with the foreign-keys PRAGMA listener.

    Args:
        database_url: Override URL (e.g. "sqlite:///:memory:" for tests). When
            None, points at `financas.db` in the app directory.

    Example:
        >>> engine = create_db_engine("sqlite:///:memory:")
        >>> engine.dialect.name
        'sqlite'
    """
    url = database_url or f"sqlite:///{get_database_path()}"
    engine = create_engine(url)
    event.listen(engine, "connect", _enable_foreign_keys)
    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a configured `sessionmaker` bound to the given engine."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
