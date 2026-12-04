"""Migration 008 tests - voucher_card gets consider_in_tithe / consider_in_offering.

The database is built at revision 007 with a Vale already registered (raw SQL).
Upgrading to 008 must add the two boolean columns as 0/0 for existing Vales and
keep every other row; downgrading removes the columns and keeps the Vales.
"""

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from db.bootstrap import build_alembic_config

NEW_COLUMNS = ["consider_in_tithe", "consider_in_offering"]


class Db:
    """Raw-SQL view over a database sitting at revision 007."""

    def __init__(self, path: Path, config: Config) -> None:
        self.path = path
        self.config = config

    def query(self, sql: str) -> list[tuple[object, ...]]:
        with sqlite3.connect(self.path) as conn:
            return conn.execute(sql).fetchall()

    def columns(self) -> list[str]:
        return [row[1] for row in self.query("PRAGMA table_info(voucher_card)")]

    def seed_voucher(self) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute("INSERT INTO person (id, name) VALUES (1, 'Sueli')")
            conn.execute(
                "INSERT INTO payment_method (id, name, type) VALUES (1, 'Alelo', 'voucher')"
            )
            conn.execute(
                "INSERT INTO voucher_card (id, payment_method_id, owner_person_id, nickname)"
                " VALUES (1, 1, 1, 'Alelo')"
            )
            conn.execute(
                "INSERT INTO voucher_recharge_term (voucher_card_id, valid_from_year,"
                " valid_from_month, amount_centavos, recharge_day)"
                " VALUES (1, 2026, 12, 80000, 5)"
            )


@pytest.fixture
def db007(tmp_path: Path) -> Db:
    path = tmp_path / "mig008.db"
    config = build_alembic_config(f"sqlite:///{path}")
    command.upgrade(config, "007")
    db = Db(path, config)
    db.seed_voucher()
    return db


def test_revision_008_follows_007() -> None:
    script = ScriptDirectory.from_config(build_alembic_config("sqlite://"))
    revision = script.get_revision("008")

    assert revision is not None, "migration revision '008' does not exist yet"
    assert revision.down_revision == "007"


def test_upgrade_adds_both_columns_false_for_existing_vales(db007: Db) -> None:
    assert not set(NEW_COLUMNS) & set(db007.columns())

    command.upgrade(db007.config, "008")

    assert set(NEW_COLUMNS) <= set(db007.columns())
    rows = db007.query(
        "SELECT id, nickname, consider_in_tithe, consider_in_offering FROM voucher_card"
    )
    assert rows == [(1, "Alelo", 0, 0)]


def test_upgrade_keeps_terms_and_payment_method(db007: Db) -> None:
    command.upgrade(db007.config, "008")

    assert db007.query("SELECT name, type FROM payment_method") == [("Alelo", "voucher")]
    assert db007.query(
        "SELECT amount_centavos, recharge_day FROM voucher_recharge_term"
    ) == [(80000, 5)]


def test_new_vale_without_flags_defaults_to_false(db007: Db) -> None:
    command.upgrade(db007.config, "008")

    with sqlite3.connect(db007.path) as conn:
        conn.execute("INSERT INTO payment_method (id, name, type) VALUES (2, 'VR', 'voucher')")
        conn.execute(
            "INSERT INTO voucher_card (payment_method_id, owner_person_id, nickname)"
            " VALUES (2, 1, 'VR')"
        )

    assert db007.query(
        "SELECT consider_in_tithe, consider_in_offering FROM voucher_card WHERE id = 2"
    ) == [(0, 0)]


def test_downgrade_removes_columns_and_keeps_the_vale(db007: Db) -> None:
    command.upgrade(db007.config, "008")

    command.downgrade(db007.config, "007")

    assert not set(NEW_COLUMNS) & set(db007.columns())
    assert db007.query("SELECT id, nickname FROM voucher_card") == [(1, "Alelo")]
