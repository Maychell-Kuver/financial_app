"""Desktop test fixtures — reuse the migrated-database setup from tests/db.

The seed tests need a real migrated SQLite session so they exercise the actual
repositories and schema constraints. Rather than duplicate the Alembic
bootstrap, we re-expose the same fixtures used by the db suite.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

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
def session(migrated_engine: Engine) -> Iterator[Session]:
    """Yield a session bound to the migrated engine; rolls back on teardown."""
    factory = create_session_factory(migrated_engine)
    db_session = factory()
    try:
        yield db_session
    finally:
        db_session.rollback()
        db_session.close()
