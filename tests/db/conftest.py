"""Database test fixtures — a migrated SQLite database per test.

Each test gets a fresh temp-file SQLite database with migration 001 already
applied (via the real Alembic bootstrap, so the migration itself is exercised)
and `PRAGMA foreign_keys = ON` enforced on every connection.

A temp file is used instead of `:memory:` because Alembic opens its own
connection; an in-memory database would not be shared between the migration run
and the test session. The file is removed on teardown.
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
    """Yield an engine pointed at a database already upgraded to head.

    Runs migration 001 through the production bootstrap so the test suite also
    validates the migration, not just the ORM metadata.
    """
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
