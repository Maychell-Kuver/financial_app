"""UI test fixtures — reuse the migrated-database fixtures from tests/db.

The db fixtures (`db_url`, `migrated_engine`, `session`) live in
`tests/db/conftest.py`, which pytest only applies within that directory. The
ui viewmodels need the same migrated database plus a `session_factory` (the
viewmodels own the commit via a unit of work and so receive a factory, not a
single session). Rather than depend on another test package's conftest, the
fixtures are re-declared here with identical behaviour.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from db.bootstrap import run_migrations
from db.session import create_db_engine, create_session_factory


@pytest.fixture
def db_url(tmp_path: Path) -> str:
    """Return a sqlite:// URL for a throwaway database file in tmp_path."""
    return f"sqlite:///{tmp_path / 'test_financas.db'}"


@pytest.fixture
def migrated_engine(db_url: str) -> Iterator[Engine]:
    """Yield an engine pointed at a database already upgraded to head."""
    run_migrations(db_url)
    engine = create_db_engine(db_url)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(migrated_engine: Engine) -> sessionmaker[Session]:
    """Yield a sessionmaker bound to the migrated engine.

    The ui layer is the owner of the transaction (unit of work), so viewmodels
    take a factory and open their own sessions.
    """
    return create_session_factory(migrated_engine)


@pytest.fixture
def session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """Yield a session bound to the migrated engine; rolls back on teardown."""
    db_session = session_factory()
    try:
        yield db_session
    finally:
        db_session.rollback()
        db_session.close()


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
