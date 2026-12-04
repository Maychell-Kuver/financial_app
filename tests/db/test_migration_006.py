"""Migration 006 tests - Vale (voucher card) tables and payment_method CHECK.

RED phase: revision "006" does not exist yet, so every test that needs it fails
(asserted explicitly by ``_require_revision_006`` so the failure reason is
"missing revision", not a typo).

The database is built at revision 005, seeded with raw SQL, then upgraded.
"""

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from db.bootstrap import build_alembic_config

VOUCHER_COLUMNS = ["id", "payment_method_id", "owner_person_id", "nickname"]
TERM_COLUMNS = [
    "id",
    "voucher_card_id",
    "valid_from_year",
    "valid_from_month",
    "amount_centavos",
    "recharge_day",
]


@dataclass
class Db:
    """Raw-SQL helper over a database file and its Alembic config."""

    path: Path
    config: Config

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def execute(self, sql: str, params: tuple = ()) -> None:
        conn = self.connect()
        try:
            with conn:
                conn.execute(sql, params)
        finally:
            conn.close()

    def rows(self, sql: str) -> list[tuple]:
        conn = self.connect()
        try:
            return conn.execute(sql).fetchall()
        finally:
            conn.close()

    def columns(self, table: str) -> list[str]:
        return [r[1] for r in self.rows(f"PRAGMA table_info({table})")]

    def tables(self) -> set[str]:
        return {r[0] for r in self.rows("SELECT name FROM sqlite_master WHERE type='table'")}

    def version(self) -> str | None:
        rows = self.rows("SELECT version_num FROM alembic_version")
        return rows[0][0] if rows else None

    def seed_base(self) -> None:
        self.execute("INSERT INTO person (id, name) VALUES (1, 'Sueli')")
        self.execute("INSERT INTO category (id, name, requires_debtor) VALUES (1, 'Geral', 0)")
        self.execute("INSERT INTO payment_method (id, name, type) VALUES (1, 'Pix', 'pix')")
        self.execute("INSERT INTO payment_method (id, name, type) VALUES (2, 'Nubank', 'card')")
        self.execute(
            "INSERT INTO card (id, payment_method_id, nickname, bank, closing_day, due_day)"
            " VALUES (1, 2, 'Nubank', 'Nu', 3, 11)"
        )
        self.execute(
            "INSERT INTO expense (id, name, total_amount, ref_month, ref_year, person_id,"
            " category_id, payment_method_id, total_installments)"
            " VALUES (1, 'Mercado', 1000, 1, 2026, 1, 1, 2, 1)"
        )

    def add_voucher(self, voucher_id: int = 1, method_id: int = 3) -> None:
        self.execute(
            "INSERT INTO payment_method (id, name, type) VALUES (?, ?, 'voucher')",
            (method_id, f"Vale {method_id}"),
        )
        self.execute(
            "INSERT INTO voucher_card (id, payment_method_id, owner_person_id, nickname)"
            " VALUES (?, ?, 1, ?)",
            (voucher_id, method_id, f"Vale {method_id}"),
        )

    def add_term(self, year: int = 2026, month: int = 12, amount: int = 80_000,
                 day: int = 5, voucher_id: int = 1) -> None:
        self.execute(
            "INSERT INTO voucher_recharge_term (voucher_card_id, valid_from_year,"
            " valid_from_month, amount_centavos, recharge_day) VALUES (?, ?, ?, ?, ?)",
            (voucher_id, year, month, amount, day),
        )

    def upgrade(self) -> None:
        _require_revision_006(self.config)
        command.upgrade(self.config, "006")

    def downgrade(self) -> None:
        _require_revision_006(self.config)
        command.downgrade(self.config, "005")


def _require_revision_006(config: Config) -> None:
    script = ScriptDirectory.from_config(config)
    try:
        revision = script.get_revision("006")
    except Exception:  # alembic raises ResolutionError for an unknown id
        revision = None
    assert revision is not None, "migration revision '006' does not exist yet"
    assert revision.down_revision == "005", (
        f"revision 006 down_revision is {revision.down_revision!r}; expected '005'"
    )


@pytest.fixture
def db005(tmp_path: Path) -> Db:
    path = tmp_path / "mig006.db"
    config = build_alembic_config(f"sqlite:///{path}")
    command.upgrade(config, "005")
    db = Db(path=path, config=config)
    db.seed_base()
    return db


@pytest.fixture
def db006(db005: Db) -> Db:
    db005.upgrade()
    return db005


# --- schema -----------------------------------------------------------------


def test_upgrade_creates_both_tables_with_expected_columns(db006: Db) -> None:
    assert {"voucher_card", "voucher_recharge_term"} <= db006.tables()
    assert db006.columns("voucher_card") == VOUCHER_COLUMNS
    assert db006.columns("voucher_recharge_term") == TERM_COLUMNS
    assert db006.version() == "006"


def test_card_table_is_not_changed(db006: Db) -> None:
    assert db006.columns("card") == [
        "id", "payment_method_id", "nickname", "bank", "closing_day", "due_day",
    ]


# --- payment_method.type CHECK ---------------------------------------------


def test_payment_method_accepts_voucher_type(db006: Db) -> None:
    db006.execute("INSERT INTO payment_method (name, type) VALUES ('Alelo', 'voucher')")

    assert ("Alelo", "voucher") in db006.rows("SELECT name, type FROM payment_method")


@pytest.mark.parametrize("valid", ["cash", "pix", "boleto", "card", "voucher"])
def test_payment_method_still_accepts_every_known_type(db006: Db, valid: str) -> None:
    db006.execute("INSERT INTO payment_method (name, type) VALUES (?, ?)", (f"x-{valid}", valid))


def test_payment_method_still_rejects_unknown_type(db006: Db) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        db006.execute("INSERT INTO payment_method (name, type) VALUES ('Z', 'alien')")


def test_payment_method_name_stays_unique(db006: Db) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        db006.execute("INSERT INTO payment_method (name, type) VALUES ('Pix', 'cash')")


# --- data preservation ------------------------------------------------------


def test_existing_rows_and_links_survive_the_upgrade(db005: Db) -> None:
    db005.upgrade()

    assert db005.rows("SELECT id, name, type FROM payment_method ORDER BY id") == [
        (1, "Pix", "pix"), (2, "Nubank", "card"),
    ]
    assert db005.rows("SELECT id, payment_method_id, nickname FROM card") == [(1, 2, "Nubank")]
    assert db005.rows("SELECT id, payment_method_id FROM expense") == [(1, 2)]


def test_foreign_keys_to_payment_method_survive(db006: Db) -> None:
    for table in ("card", "expense", "voucher_card"):
        fks = db006.rows(f"PRAGMA foreign_key_list({table})")
        assert any(fk[2] == "payment_method" for fk in fks), table


# --- constraints of the new tables -----------------------------------------


def test_voucher_card_payment_method_is_unique(db006: Db) -> None:
    db006.add_voucher(voucher_id=1, method_id=3)

    with pytest.raises(sqlite3.IntegrityError):
        db006.execute(
            "INSERT INTO voucher_card (payment_method_id, owner_person_id, nickname)"
            " VALUES (3, 1, 'Outro')"
        )


def test_voucher_card_owner_must_exist(db006: Db) -> None:
    db006.execute("INSERT INTO payment_method (id, name, type) VALUES (9, 'V', 'voucher')")

    with pytest.raises(sqlite3.IntegrityError):
        db006.execute(
            "INSERT INTO voucher_card (payment_method_id, owner_person_id, nickname)"
            " VALUES (9, 999, 'V')"
        )


def test_term_unique_per_voucher_and_month(db006: Db) -> None:
    db006.add_voucher()
    db006.add_term(2026, 12)

    with pytest.raises(sqlite3.IntegrityError):
        db006.add_term(2026, 12, amount=99)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"month": 0}, {"month": 13},
        {"amount": 0}, {"amount": -1},
        {"day": 0}, {"day": 32},
    ],
)
def test_term_checks_reject_out_of_range_values(db006: Db, kwargs: dict[str, int]) -> None:
    db006.add_voucher()

    with pytest.raises(sqlite3.IntegrityError):
        db006.add_term(**kwargs)


@pytest.mark.parametrize("kwargs", [{"month": 1, "day": 1}, {"month": 12, "day": 31}])
def test_term_checks_accept_boundaries(db006: Db, kwargs: dict[str, int]) -> None:
    db006.add_voucher()

    db006.add_term(**kwargs)


def test_term_voucher_must_exist(db006: Db) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        db006.add_term(voucher_id=404)


# --- downgrade --------------------------------------------------------------


def test_downgrade_drops_tables_and_restores_check_keeping_data(db005: Db) -> None:
    db005.upgrade()
    db005.downgrade()

    assert not {"voucher_card", "voucher_recharge_term"} & db005.tables()
    assert db005.version() == "005"
    assert db005.rows("SELECT id, name, type FROM payment_method ORDER BY id") == [
        (1, "Pix", "pix"), (2, "Nubank", "card"),
    ]
    assert db005.rows("SELECT id FROM expense") == [(1,)]
    with pytest.raises(sqlite3.IntegrityError):
        db005.execute("INSERT INTO payment_method (name, type) VALUES ('V', 'voucher')")


def test_downgrade_refuses_when_a_voucher_payment_method_exists(db006: Db) -> None:
    db006.add_voucher()

    with pytest.raises(Exception, match="voucher"):
        db006.downgrade()

    assert db006.version() == "006"
    assert "voucher_card" in db006.tables()
    assert db006.rows("SELECT type FROM payment_method WHERE id = 3") == [("voucher",)]


def test_upgrade_fails_loudly_when_a_table_already_exists(db005: Db) -> None:
    _require_revision_006(db005.config)
    db005.execute("CREATE TABLE voucher_card (id INTEGER PRIMARY KEY)")

    with pytest.raises(Exception, match="voucher_card"):
        command.upgrade(db005.config, "006")

    assert db005.version() == "005"
