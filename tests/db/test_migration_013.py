"""Migration 013 tests - creditor role, payment_info, expense.creditor_id, person_debt.

The database is built at revision 012 with one owner and one debtor plus an
expense. Upgrading to 013 must keep every row, add person.can_be_creditor
(default 0) and person.payment_info (default ''), widen ck_person_has_role so a
creditor-only person is valid, add expense.creditor_id (FK person, nullable) and
accept the 'person_debt' payment method type (the method row itself is created
by the desktop bootstrap, not here). The downgrade is refused while data would
be lost (a creditor-only person, or an expense using a 'person_debt' method).
"""

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from db.bootstrap import build_alembic_config


class Db:
    """Raw-SQL view over a database sitting at revision 012."""

    def __init__(self, path: Path, config: Config) -> None:
        self.path = path
        self.config = config

    def query(self, sql: str) -> list[tuple[object, ...]]:
        with sqlite3.connect(self.path) as conn:
            return conn.execute(sql).fetchall()

    def execute(self, sql: str) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute(sql)

    def columns(self, table: str) -> list[str]:
        return [row[1] for row in self.query(f"PRAGMA table_info({table})")]

    def seed(self) -> None:
        self.execute("INSERT INTO person (id, name, can_own, can_be_debtor) VALUES (1, 'Sueli', 1, 0)")
        self.execute("INSERT INTO person (id, name, can_own, can_be_debtor) VALUES (2, 'Pai', 0, 1)")
        self.execute("INSERT INTO category (id, name, requires_debtor) VALUES (1, 'G', 1)")
        self.execute("INSERT INTO payment_method (id, name, type) VALUES (1, 'Pix', 'pix')")
        self.execute(
            "INSERT INTO expense (id, name, total_amount, ref_month, ref_year,"
            " person_id, debtor_id, category_id, payment_method_id)"
            " VALUES (1, 'Mercado', 1000, 1, 2026, 1, 2, 1, 1)"
        )


@pytest.fixture
def db012(tmp_path: Path) -> Db:
    path = tmp_path / "mig013.db"
    config = build_alembic_config(f"sqlite:///{path}")
    command.upgrade(config, "012")
    db = Db(path, config)
    db.seed()
    return db


def test_revision_013_follows_012() -> None:
    script = ScriptDirectory.from_config(build_alembic_config("sqlite://"))
    revision = script.get_revision("013")

    assert revision is not None, "migration revision '013' does not exist yet"
    assert revision.down_revision == "012"


def test_upgrade_adds_person_columns_with_defaults_and_keeps_rows(db012: Db) -> None:
    command.upgrade(db012.config, "013")

    assert {"can_be_creditor", "payment_info"} <= set(db012.columns("person"))
    assert db012.query(
        "SELECT id, name, can_own, can_be_debtor, can_be_creditor, payment_info"
        " FROM person ORDER BY id"
    ) == [(1, "Sueli", 1, 0, 0, ""), (2, "Pai", 0, 1, 0, "")]


def test_upgrade_adds_expense_creditor_id_and_keeps_links(db012: Db) -> None:
    command.upgrade(db012.config, "013")

    assert "creditor_id" in db012.columns("expense")
    assert db012.query("SELECT person_id, debtor_id, creditor_id FROM expense") == [
        (1, 2, None)
    ]


def test_creditor_id_is_a_foreign_key_to_person(db012: Db) -> None:
    command.upgrade(db012.config, "013")

    with pytest.raises(sqlite3.IntegrityError):
        db012.execute("UPDATE expense SET creditor_id = 99 WHERE id = 1")


def test_creditor_only_person_is_valid(db012: Db) -> None:
    command.upgrade(db012.config, "013")

    db012.execute(
        "INSERT INTO person (id, name, can_own, can_be_debtor, can_be_creditor,"
        " payment_info) VALUES (3, 'Matheus', 0, 0, 1, 'Pix CPF 123')"
    )

    assert db012.query("SELECT payment_info FROM person WHERE id = 3") == [
        ("Pix CPF 123",)
    ]


def test_check_still_rejects_a_person_without_any_role(db012: Db) -> None:
    command.upgrade(db012.config, "013")

    with pytest.raises(sqlite3.IntegrityError):
        db012.execute(
            "INSERT INTO person (name, can_own, can_be_debtor, can_be_creditor)"
            " VALUES ('Zed', 0, 0, 0)"
        )


def test_person_debt_payment_method_is_accepted_and_junk_is_not(db012: Db) -> None:
    command.upgrade(db012.config, "013")

    db012.execute("INSERT INTO payment_method (name, type) VALUES ('Dívida', 'person_debt')")
    with pytest.raises(sqlite3.IntegrityError):
        db012.execute("INSERT INTO payment_method (name, type) VALUES ('X', 'alien')")


def test_downgrade_restores_schema_and_keeps_data(db012: Db) -> None:
    command.upgrade(db012.config, "013")

    command.downgrade(db012.config, "012")

    assert not {"can_be_creditor", "payment_info"} & set(db012.columns("person"))
    assert "creditor_id" not in db012.columns("expense")
    assert db012.query("SELECT person_id, debtor_id FROM expense") == [(1, 2)]
    with pytest.raises(sqlite3.IntegrityError):
        db012.execute("INSERT INTO payment_method (name, type) VALUES ('D', 'person_debt')")


def test_downgrade_refused_with_a_creditor_only_person(db012: Db) -> None:
    command.upgrade(db012.config, "013")
    db012.execute(
        "INSERT INTO person (name, can_own, can_be_debtor, can_be_creditor)"
        " VALUES ('Matheus', 0, 0, 1)"
    )

    with pytest.raises(Exception, match="creditor"):
        command.downgrade(db012.config, "012")

    assert db012.query("SELECT version_num FROM alembic_version") == [("013",)]


def test_downgrade_removes_the_unused_person_debt_method(db012: Db) -> None:
    command.upgrade(db012.config, "013")
    db012.execute("INSERT INTO payment_method (name, type) VALUES ('Dívida com pessoa', 'person_debt')")

    command.downgrade(db012.config, "012")

    assert db012.query("SELECT COUNT(*) FROM payment_method WHERE name = 'Dívida com pessoa'") == [(0,)]


def test_downgrade_refused_when_an_expense_uses_the_person_debt_method(
    db012: Db,
) -> None:
    command.upgrade(db012.config, "013")
    db012.execute("INSERT INTO payment_method (name, type) VALUES ('Dívida com pessoa', 'person_debt')")
    db012.execute(
        "INSERT INTO expense (id, name, total_amount, ref_month, ref_year,"
        " person_id, category_id, payment_method_id)"
        " SELECT 2, 'Dívida', 30000, 1, 2026, 1, 1, id FROM payment_method"
        " WHERE type = 'person_debt'"
    )

    with pytest.raises(Exception, match="person_debt"):
        command.downgrade(db012.config, "012")

    assert db012.query("SELECT version_num FROM alembic_version") == [("013",)]


def test_upgrade_fails_loudly_when_a_new_column_already_exists(db012: Db) -> None:
    db012.execute("ALTER TABLE person ADD COLUMN payment_info TEXT")

    with pytest.raises(Exception, match="payment_info"):
        command.upgrade(db012.config, "013")

    assert db012.query("SELECT version_num FROM alembic_version") == [("012",)]
