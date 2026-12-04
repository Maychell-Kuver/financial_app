"""Contract of the shared database fixtures in tests/conftest.py.

The suite migrates the schema once per session into a template file and copies
it for every test (speed: the per-test Alembic run cost ~0.11s x 400+ tests).
These tests pin down that the copy is a faithful, isolated migrated database.
"""

import sqlite3
from pathlib import Path

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from db.bootstrap import build_alembic_config


def _head() -> str | None:
    return ScriptDirectory.from_config(build_alembic_config()).get_current_head()


def _person_count(db_file: Path) -> int:
    conn = sqlite3.connect(db_file)
    try:
        return conn.execute("SELECT COUNT(*) FROM person").fetchone()[0]
    finally:
        conn.close()


def test_migrated_engine_is_at_head(migrated_engine: Engine) -> None:
    with migrated_engine.connect() as conn:
        assert MigrationContext.configure(conn).get_current_revision() == _head()


def test_session_enforces_foreign_keys(session: Session) -> None:
    assert session.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_template_is_migrated_to_head(migrated_template: Path) -> None:
    engine = create_engine(f"sqlite:///{migrated_template}")
    try:
        with engine.connect() as conn:
            assert MigrationContext.configure(conn).get_current_revision() == _head()
    finally:
        engine.dispose()


def test_test_database_is_a_copy_not_the_template(
    db_url: str, migrated_template: Path
) -> None:
    assert Path(db_url.removeprefix("sqlite:///")) != migrated_template


def test_committed_rows_do_not_leak_into_the_template(
    session_factory: sessionmaker[Session], migrated_template: Path
) -> None:
    with session_factory() as db_session:
        db_session.execute(text("INSERT INTO person (name) VALUES ('Vazamento')"))
        db_session.commit()

    assert _person_count(migrated_template) == 0
