"""Migration 012 tests - item catalog and expense items (additive).

The database is built at revision 011 with one expense (raw SQL). Upgrading must
create ``item_group``, ``item_subgroup``, ``product`` and ``expense_item``, seed
the example groups and keep every existing row. Downgrade drops the four tables.
"""

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from db.bootstrap import build_alembic_config

NEW_TABLES = {"item_group", "item_subgroup", "product", "expense_item"}


class Db:
    """Raw-SQL view over a database sitting at revision 011."""

    def __init__(self, path: Path, config: Config) -> None:
        self.path = path
        self.config = config

    def query(self, sql: str) -> list[tuple[object, ...]]:
        with sqlite3.connect(self.path) as conn:
            return conn.execute(sql).fetchall()

    def execute(self, sql: str) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute(sql)

    def tables(self) -> set[str]:
        rows = self.query("SELECT name FROM sqlite_master WHERE type = 'table'")
        return {row[0] for row in rows}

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
def db011(tmp_path: Path) -> Db:
    path = tmp_path / "mig012.db"
    config = build_alembic_config(f"sqlite:///{path}")
    command.upgrade(config, "011")
    db = Db(path, config)
    db.seed()
    return db


def test_revision_012_follows_011() -> None:
    script = ScriptDirectory.from_config(build_alembic_config("sqlite://"))
    revision = script.get_revision("012")

    assert revision is not None, "migration revision '012' does not exist yet"
    assert revision.down_revision == "011"


def test_upgrade_creates_the_four_item_tables(db011: Db) -> None:
    command.upgrade(db011.config, "012")

    assert NEW_TABLES <= db011.tables()


def test_upgrade_seeds_the_example_groups_and_subgroups(db011: Db) -> None:
    command.upgrade(db011.config, "012")

    groups = {row[0] for row in db011.query("SELECT name FROM item_group")}
    meat = db011.query(
        "SELECT s.name FROM item_subgroup s JOIN item_group g ON g.id = s.group_id"
        " WHERE g.name = 'Dieta' ORDER BY s.name"
    )
    chocolate = db011.query(
        "SELECT s.name FROM item_subgroup s JOIN item_group g ON g.id = s.group_id"
        " WHERE g.name = 'Besteira'"
    )
    assert groups == {"Dieta", "Besteira", "Limpeza"}
    assert [row[0] for row in meat] == ["Carboidrato", "Carne", "Fruta", "Verdura"]
    assert "Chocolate" in {row[0] for row in chocolate}


def test_seeded_groups_and_subgroups_are_active(db011: Db) -> None:
    command.upgrade(db011.config, "012")

    assert db011.query("SELECT COUNT(*) FROM item_group WHERE active = 0") == [(0,)]
    assert db011.query("SELECT COUNT(*) FROM item_subgroup WHERE active = 0") == [(0,)]


def test_upgrade_starts_with_no_products_and_no_items(db011: Db) -> None:
    command.upgrade(db011.config, "012")

    assert db011.query("SELECT COUNT(*) FROM product") == [(0,)]
    assert db011.query("SELECT COUNT(*) FROM expense_item") == [(0,)]


def test_upgrade_keeps_existing_expenses_untouched(db011: Db) -> None:
    command.upgrade(db011.config, "012")

    assert db011.query("SELECT id, name, total_amount FROM expense") == [
        (1, "Feira", 1000)
    ]


def test_downgrade_drops_the_item_tables_keeping_expenses(db011: Db) -> None:
    command.upgrade(db011.config, "012")

    command.downgrade(db011.config, "011")

    assert not (NEW_TABLES & db011.tables())
    assert db011.query("SELECT id, name FROM expense") == [(1, "Feira")]


def test_upgrade_fails_loudly_when_a_table_already_exists(db011: Db) -> None:
    db011.execute("CREATE TABLE item_group (id INTEGER PRIMARY KEY)")

    with pytest.raises(Exception, match="item_group"):
        command.upgrade(db011.config, "012")

    assert db011.query("SELECT version_num FROM alembic_version") == [("011",)]
