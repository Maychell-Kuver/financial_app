"""Migration 010 tests - category gets an ``active`` flag (default 1).

The database is built at revision 009 with two categories (raw SQL) and an
expense using one of them. Upgrading must add ``active`` as INTEGER NOT NULL
with default 1 (existing rows stay active) and keep the expense link.
Downgrade drops the column and keeps the data.
"""

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from db.bootstrap import build_alembic_config


class Db:
    """Raw-SQL view over a database sitting at revision 009."""

    def __init__(self, path: Path, config: Config) -> None:
        self.path = path
        self.config = config

    def query(self, sql: str) -> list[tuple[object, ...]]:
        with sqlite3.connect(self.path) as conn:
            return conn.execute(sql).fetchall()

    def execute(self, sql: str) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute(sql)

    def columns(self) -> list[str]:
        return [row[1] for row in self.query("PRAGMA table_info(category)")]

    def seed(self) -> None:
        self.execute("INSERT INTO category (id, name) VALUES (1, 'Mercado')")
        self.execute(
            "INSERT INTO category (id, name, requires_debtor) VALUES (2, 'Devem', 1)"
        )
        self.execute("INSERT INTO person (id, name) VALUES (1, 'Sueli')")
        self.execute("INSERT INTO payment_method (id, name, type) VALUES (1, 'Pix', 'pix')")
        self.execute(
            "INSERT INTO expense (id, name, total_amount, ref_month, ref_year,"
            " person_id, category_id, payment_method_id)"
            " VALUES (1, 'Feira', 1000, 1, 2026, 1, 1, 1)"
        )


@pytest.fixture
def db009(tmp_path: Path) -> Db:
    path = tmp_path / "mig010.db"
    config = build_alembic_config(f"sqlite:///{path}")
    command.upgrade(config, "009")
    db = Db(path, config)
    db.seed()
    return db


def test_revision_010_follows_009() -> None:
    script = ScriptDirectory.from_config(build_alembic_config("sqlite://"))
    revision = script.get_revision("010")

    assert revision is not None, "migration revision '010' does not exist yet"
    assert revision.down_revision == "009"


def test_upgrade_adds_active_and_keeps_existing_categories_active(db009: Db) -> None:
    command.upgrade(db009.config, "010")

    assert "active" in db009.columns()
    assert db009.query("SELECT id, name, requires_debtor, active FROM category ORDER BY id") == [
        (1, "Mercado", 0, 1),
        (2, "Devem", 1, 1),
    ]


def test_upgrade_keeps_the_expense_link(db009: Db) -> None:
    command.upgrade(db009.config, "010")

    assert db009.query("SELECT category_id FROM expense") == [(1,)]


def test_new_category_defaults_to_active(db009: Db) -> None:
    command.upgrade(db009.config, "010")

    db009.execute("INSERT INTO category (id, name) VALUES (3, 'Pets')")

    assert db009.query("SELECT active FROM category WHERE id = 3") == [(1,)]


def test_name_stays_unique_after_upgrade(db009: Db) -> None:
    command.upgrade(db009.config, "010")

    with pytest.raises(sqlite3.IntegrityError):
        db009.execute("INSERT INTO category (name) VALUES ('Mercado')")


def test_downgrade_drops_active_and_keeps_data(db009: Db) -> None:
    command.upgrade(db009.config, "010")

    command.downgrade(db009.config, "009")

    assert "active" not in db009.columns()
    assert db009.query("SELECT id, name FROM category ORDER BY id") == [
        (1, "Mercado"),
        (2, "Devem"),
    ]
    assert db009.query("SELECT category_id FROM expense") == [(1,)]


def test_upgrade_fails_loudly_when_active_already_exists(db009: Db) -> None:
    db009.execute("ALTER TABLE category ADD COLUMN active INTEGER")

    with pytest.raises(Exception, match="active"):
        command.upgrade(db009.config, "010")

    assert db009.query("SELECT version_num FROM alembic_version") == [("009",)]
