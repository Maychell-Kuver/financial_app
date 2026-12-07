"""Migration 011 tests - expense gets a nullable ``recurrence_id`` + index.

The database is built at revision 010 with one expense (raw SQL). Upgrading must
add ``recurrence_id`` as a nullable INTEGER (existing rows stay NULL) and the
``idx_expense_recurrence`` index. Downgrade drops both and keeps the data.
"""

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from db.bootstrap import build_alembic_config


class Db:
    """Raw-SQL view over a database sitting at revision 010."""

    def __init__(self, path: Path, config: Config) -> None:
        self.path = path
        self.config = config

    def query(self, sql: str) -> list[tuple[object, ...]]:
        with sqlite3.connect(self.path) as conn:
            return conn.execute(sql).fetchall()

    def execute(self, sql: str) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute(sql)

    def columns(self) -> dict[str, int]:
        """Column name -> notnull flag of the expense table."""
        return {row[1]: row[3] for row in self.query("PRAGMA table_info(expense)")}

    def indexes(self) -> list[str]:
        return [row[1] for row in self.query("PRAGMA index_list(expense)")]

    def seed(self) -> None:
        self.execute("INSERT INTO category (id, name) VALUES (1, 'Mercado')")
        self.execute("INSERT INTO person (id, name) VALUES (1, 'Sueli')")
        self.execute("INSERT INTO payment_method (id, name, type) VALUES (1, 'Pix', 'pix')")
        self.execute(
            "INSERT INTO expense (id, name, total_amount, ref_month, ref_year,"
            " person_id, category_id, payment_method_id)"
            " VALUES (1, 'Feira', 1000, 1, 2026, 1, 1, 1)"
        )


@pytest.fixture
def db010(tmp_path: Path) -> Db:
    path = tmp_path / "mig011.db"
    config = build_alembic_config(f"sqlite:///{path}")
    command.upgrade(config, "010")
    db = Db(path, config)
    db.seed()
    return db


def test_revision_011_follows_010() -> None:
    script = ScriptDirectory.from_config(build_alembic_config("sqlite://"))
    revision = script.get_revision("011")

    assert revision is not None, "migration revision '011' does not exist yet"
    assert revision.down_revision == "010"


def test_upgrade_adds_a_nullable_recurrence_id_and_its_index(db010: Db) -> None:
    command.upgrade(db010.config, "011")

    assert db010.columns()["recurrence_id"] == 0  # notnull flag off
    assert "idx_expense_recurrence" in db010.indexes()


def test_upgrade_leaves_existing_expenses_without_recurrence(db010: Db) -> None:
    command.upgrade(db010.config, "011")

    assert db010.query("SELECT id, name, recurrence_id FROM expense") == [
        (1, "Feira", None)
    ]


def test_downgrade_drops_the_column_and_the_index_keeping_data(db010: Db) -> None:
    command.upgrade(db010.config, "011")

    command.downgrade(db010.config, "010")

    assert "recurrence_id" not in db010.columns()
    assert "idx_expense_recurrence" not in db010.indexes()
    assert db010.query("SELECT id, name FROM expense") == [(1, "Feira")]


def test_upgrade_fails_loudly_when_the_column_already_exists(db010: Db) -> None:
    db010.execute("ALTER TABLE expense ADD COLUMN recurrence_id INTEGER")

    with pytest.raises(Exception, match="recurrence_id"):
        command.upgrade(db010.config, "011")

    assert db010.query("SELECT version_num FROM alembic_version") == [("010",)]
