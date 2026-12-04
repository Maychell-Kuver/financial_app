"""Migration 009 tests - person.type becomes the can_own / can_be_debtor flags.

The database is built at revision 008 with one member and one debtor (raw SQL),
plus an expense linking them. Upgrading to 009 must backfill the flags from
``type`` (member -> owns, debtor -> owes), drop ``type`` and its CHECK, and add
``CHECK (can_own = 1 OR can_be_debtor = 1)``. The downgrade rebuilds ``type``
(owner -> 'member', debtor-only -> 'debtor'); a person with both flags comes
back as 'member', losing the debtor role (documented, accepted loss).
"""

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from db.bootstrap import build_alembic_config

NEW_COLUMNS = ["can_own", "can_be_debtor"]


class Db:
    """Raw-SQL view over a database sitting at revision 008."""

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
        return [row[1] for row in self.query("PRAGMA table_info(person)")]

    def seed_people(self) -> None:
        self.execute("INSERT INTO person (id, name, type) VALUES (1, 'Sueli', 'member')")
        self.execute("INSERT INTO person (id, name, type) VALUES (2, 'Pai', 'debtor')")
        self.execute("INSERT INTO category (id, name, requires_debtor) VALUES (1, 'G', 1)")
        self.execute("INSERT INTO payment_method (id, name, type) VALUES (1, 'Pix', 'pix')")
        self.execute(
            "INSERT INTO expense (id, name, total_amount, ref_month, ref_year,"
            " person_id, debtor_id, category_id, payment_method_id)"
            " VALUES (1, 'Mercado', 1000, 1, 2026, 1, 2, 1, 1)"
        )


@pytest.fixture
def db008(tmp_path: Path) -> Db:
    path = tmp_path / "mig009.db"
    config = build_alembic_config(f"sqlite:///{path}")
    command.upgrade(config, "008")
    db = Db(path, config)
    db.seed_people()
    return db


def test_revision_009_follows_008() -> None:
    script = ScriptDirectory.from_config(build_alembic_config("sqlite://"))
    revision = script.get_revision("009")

    assert revision is not None, "migration revision '009' does not exist yet"
    assert revision.down_revision == "008"


def test_upgrade_backfills_flags_from_type_and_drops_type(db008: Db) -> None:
    command.upgrade(db008.config, "009")

    columns = db008.columns()
    assert set(NEW_COLUMNS) <= set(columns) and "type" not in columns
    assert db008.query(
        "SELECT id, name, can_own, can_be_debtor FROM person ORDER BY id"
    ) == [(1, "Sueli", 1, 0), (2, "Pai", 0, 1)]


def test_upgrade_keeps_the_expense_links(db008: Db) -> None:
    command.upgrade(db008.config, "009")

    assert db008.query("SELECT person_id, debtor_id FROM expense") == [(1, 2)]


def test_new_person_with_name_only_defaults_to_owner(db008: Db) -> None:
    command.upgrade(db008.config, "009")

    db008.execute("INSERT INTO person (id, name) VALUES (3, 'Nova')")

    assert db008.query("SELECT can_own, can_be_debtor FROM person WHERE id = 3") == [
        (1, 0)
    ]


def test_check_rejects_a_person_without_any_role_on_insert_and_update(
    db008: Db,
) -> None:
    command.upgrade(db008.config, "009")

    with pytest.raises(sqlite3.IntegrityError):
        db008.execute(
            "INSERT INTO person (name, can_own, can_be_debtor) VALUES ('Zed', 0, 0)"
        )
    with pytest.raises(sqlite3.IntegrityError):
        db008.execute("UPDATE person SET can_own = 0 WHERE id = 1")
    assert db008.query("SELECT can_own, can_be_debtor FROM person WHERE id = 1") == [
        (1, 0)
    ]


def test_check_accepts_both_roles_together(db008: Db) -> None:
    command.upgrade(db008.config, "009")

    db008.execute("UPDATE person SET can_be_debtor = 1 WHERE id = 1")

    assert db008.query("SELECT can_own, can_be_debtor FROM person WHERE id = 1") == [
        (1, 1)
    ]


def test_name_stays_unique_after_upgrade(db008: Db) -> None:
    command.upgrade(db008.config, "009")

    with pytest.raises(sqlite3.IntegrityError):
        db008.execute("INSERT INTO person (name) VALUES ('Sueli')")


def test_downgrade_restores_type_and_keeps_data(db008: Db) -> None:
    command.upgrade(db008.config, "009")
    db008.execute("UPDATE person SET can_be_debtor = 1 WHERE id = 1")  # both roles

    command.downgrade(db008.config, "008")

    columns = db008.columns()
    assert "type" in columns and not set(NEW_COLUMNS) & set(columns)
    # owner (even with both roles) -> member; debtor-only -> debtor
    assert db008.query("SELECT id, name, type FROM person ORDER BY id") == [
        (1, "Sueli", "member"),
        (2, "Pai", "debtor"),
    ]
    assert db008.query("SELECT person_id, debtor_id FROM expense") == [(1, 2)]


def test_downgrade_restores_the_type_check(db008: Db) -> None:
    command.upgrade(db008.config, "009")
    command.downgrade(db008.config, "008")

    with pytest.raises(sqlite3.IntegrityError):
        db008.execute("INSERT INTO person (name, type) VALUES ('Zed', 'alien')")


def test_upgrade_fails_loudly_when_a_new_column_already_exists(db008: Db) -> None:
    db008.execute("ALTER TABLE person ADD COLUMN can_own INTEGER")

    with pytest.raises(Exception, match="can_own"):
        command.upgrade(db008.config, "009")

    assert db008.query("SELECT version_num FROM alembic_version") == [("008",)]
