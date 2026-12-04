"""Migration 004 tests - correct stored credit competence (invoice rule).

The database is built at revision 003, seeded with raw SQL holding the data
as the OLD rule left it (competence = purchase month even when the purchase
day is <= closing_day), then upgraded to 004. Expected values are fixed
literals so the invoice rule is pinned independently of `core`.

Invoice rule used by the literals (closing 3, due 11 unless stated):
a purchase on day <= closing_day belongs to the previous month's competence.

Covers: correction of old-rule rows, untouched rows (day > closing, non-credit,
purchase-less), id and payment preservation, idempotence, skip-and-log of
unusable rows, fresh-upgrade no-op, and a no-op downgrade.
"""

import logging
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from hypothesis import given, settings
from hypothesis import strategies as st

from db.bootstrap import build_alembic_config

Row = tuple[int, int, str, int, int]  # id, number, due_date, ref_month, ref_year
Stored = tuple[str, int, int]  # due_date, reference_month, reference_year


@dataclass
class SeededDb:
    """Raw-SQL seeder over a database sitting at revision 003."""

    path: Path
    config: Config

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def seed_base(self) -> None:
        with self.connect() as conn:
            conn.execute("INSERT INTO person (id, name) VALUES (1, 'Ana')")
            conn.execute(
                "INSERT INTO category (id, name, requires_debtor) "
                "VALUES (1, 'Geral', 0)"
            )
            conn.execute(
                "INSERT INTO payment_method (id, name, type) VALUES "
                "(1, 'Pix', 'pix'), (2, 'Boleto', 'boleto'), (3, 'Dinheiro', 'cash')"
            )

    def add_card(self, pm_id: int, closing_day: int, due_day: int) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO payment_method (id, name, type) "
                "VALUES (?, ?, 'card')",
                (pm_id, f"Card{pm_id}"),
            )
            conn.execute(
                "INSERT INTO card (payment_method_id, nickname, bank, "
                "closing_day, due_day) VALUES (?, 'n', 'b', ?, ?)",
                (pm_id, closing_day, due_day),
            )

    def add_card_method_without_card(self, pm_id: int) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO payment_method (id, name, type) "
                "VALUES (?, ?, 'card')",
                (pm_id, f"Orphan{pm_id}"),
            )

    def add_expense(
        self,
        expense_id: int,
        pm_id: int,
        modality: str | None,
        purchase_date: str | None,
        total: int,
        stored: list[Stored],
    ) -> list[int]:
        """Insert an expense with one installment per stored triple.

        Each triple is (due_date, reference_month, reference_year) exactly as
        the old rule left it. Returns installment ids.
        """
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO expense (id, name, total_amount, purchase_date, "
                "ref_month, ref_year, person_id, category_id, "
                "payment_method_id, modality, total_installments) "
                "VALUES (?, 'e', 1000, ?, 11, 2026, 1, 1, ?, ?, ?)",
                (expense_id, purchase_date, pm_id, modality, total),
            )
            return self._insert_installments(conn, expense_id, stored)

    def _insert_installments(
        self, conn: sqlite3.Connection, expense_id: int, stored: list[Stored]
    ) -> list[int]:
        ids: list[int] = []
        for number, (due, month, year) in enumerate(stored, start=1):
            cur = conn.execute(
                "INSERT INTO installment (expense_id, number, amount, due_date, "
                "reference_month, reference_year) VALUES (?, ?, 100, ?, ?, ?)",
                (expense_id, number, due, month, year),
            )
            ids.append(int(cur.lastrowid))
        return ids

    def add_payment(self, installment_id: int) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO payment (installment_id, date, amount) "
                "VALUES (?, '2026-12-01', 100)",
                (installment_id,),
            )

    def installments(self) -> list[Row]:
        with self.connect() as conn:
            return conn.execute(
                "SELECT id, number, due_date, reference_month, reference_year "
                "FROM installment ORDER BY id"
            ).fetchall()

    def payments(self) -> list[tuple[int, int]]:
        with self.connect() as conn:
            return conn.execute(
                "SELECT id, installment_id FROM payment ORDER BY id"
            ).fetchall()

    def upgrade_to_004(self) -> None:
        command.upgrade(self.config, "004")

    def downgrade_to_003(self) -> None:
        command.downgrade(self.config, "003")


def _build_db(directory: Path, name: str = "mig004.db") -> SeededDb:
    path = directory / name
    config = build_alembic_config(f"sqlite:///{path}")
    command.upgrade(config, "003")
    db = SeededDb(path=path, config=config)
    db.seed_base()
    return db


@pytest.fixture
def seeded(tmp_path: Path) -> SeededDb:
    """Database at revision 003 with person, category and basic methods."""
    return _build_db(tmp_path)


def _by_id(rows: list[Row]) -> dict[int, Row]:
    return {row[0]: row for row in rows}


# --- correction of old-rule credit rows -------------------------------------


def test_purchase_after_closing_day_keeps_data(seeded: SeededDb) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, "credit", "2026-11-10", 1, [("2026-12-11", 11, 2026)]
    )
    seeded.upgrade_to_004()
    row = _by_id(seeded.installments())[ids[0]]
    assert row == (ids[0], 1, "2026-12-11", 11, 2026)


def test_purchase_before_closing_day_gets_previous_month_competence(
    seeded: SeededDb,
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, "credit", "2026-11-02", 1, [("2026-11-11", 11, 2026)]
    )
    seeded.upgrade_to_004()
    row = _by_id(seeded.installments())[ids[0]]
    assert row[2:] == ("2026-11-11", 10, 2026)


def test_purchase_on_closing_day_belongs_to_previous_month(
    seeded: SeededDb,
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, "credit", "2026-12-03", 1, [("2026-12-11", 12, 2026)]
    )
    seeded.upgrade_to_004()
    row = _by_id(seeded.installments())[ids[0]]
    assert row[2:] == ("2026-12-11", 11, 2026)


def test_purchase_on_day_after_closing_keeps_current_month(
    seeded: SeededDb,
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, "credit", "2026-12-04", 1, [("2027-01-11", 12, 2026)]
    )
    seeded.upgrade_to_004()
    row = _by_id(seeded.installments())[ids[0]]
    assert row[2:] == ("2027-01-11", 12, 2026)


def test_multi_installment_competence_is_shifted_back_one_month(
    seeded: SeededDb,
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, "credit", "2026-11-02", 3,
        [("2026-11-11", 11, 2026), ("2026-12-11", 12, 2026),
         ("2027-01-11", 1, 2027)],
    )
    seeded.upgrade_to_004()
    rows = _by_id(seeded.installments())
    assert [rows[i][2:] for i in ids] == [
        ("2026-11-11", 10, 2026),
        ("2026-12-11", 11, 2026),
        ("2027-01-11", 12, 2026),
    ]


def test_january_purchase_before_closing_rolls_back_to_december(
    seeded: SeededDb,
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, "credit", "2027-01-02", 1, [("2027-01-11", 1, 2027)]
    )
    seeded.upgrade_to_004()
    row = _by_id(seeded.installments())[ids[0]]
    assert row[2:] == ("2027-01-11", 12, 2026)


def test_null_modality_on_card_is_treated_as_credit(seeded: SeededDb) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, None, "2026-11-02", 1, [("2026-11-11", 11, 2026)]
    )
    seeded.upgrade_to_004()
    row = _by_id(seeded.installments())[ids[0]]
    assert row[2:] == ("2026-11-11", 10, 2026)


# --- rows that must stay untouched -----------------------------------------


def test_non_credit_and_purchase_less_rows_keep_stored_data(
    seeded: SeededDb,
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    seeded.add_expense(1, 1, None, "2026-11-02", 1, [("2026-12-20", 12, 2026)])
    seeded.add_expense(2, 2, None, "2026-11-02", 1, [("2026-11-25", 11, 2026)])
    seeded.add_expense(3, 3, None, None, 1, [("2026-11-02", 11, 2026)])
    seeded.add_expense(
        4, 10, "debit", "2026-11-02", 1, [("2026-12-15", 12, 2026)]
    )
    seeded.add_expense(5, 10, "credit", None, 1, [("2026-12-09", 12, 2026)])
    before = seeded.installments()
    seeded.upgrade_to_004()
    assert seeded.installments() == before


# --- ids and payments -------------------------------------------------------


def test_installment_ids_and_payment_links_are_preserved(
    seeded: SeededDb,
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, "credit", "2026-11-02", 2,
        [("2026-11-11", 11, 2026), ("2026-12-11", 12, 2026)],
    )
    for installment_id in ids:
        seeded.add_payment(installment_id)
    ids_before = [row[0] for row in seeded.installments()]
    payments_before = seeded.payments()
    seeded.upgrade_to_004()
    assert [row[0] for row in seeded.installments()] == ids_before
    assert seeded.payments() == payments_before


# --- idempotence, skip and log, fresh upgrade, downgrade -------------------


def test_running_004_twice_yields_identical_data(seeded: SeededDb) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    seeded.add_expense(
        1, 10, "credit", "2026-11-02", 3,
        [("2026-11-11", 11, 2026), ("2026-12-11", 12, 2026),
         ("2027-01-11", 1, 2027)],
    )
    seeded.upgrade_to_004()
    first = seeded.installments()
    seeded.downgrade_to_003()
    seeded.upgrade_to_004()
    assert seeded.installments() == first


def test_installment_number_above_total_is_skipped_and_logged(
    seeded: SeededDb, caplog: pytest.LogCaptureFixture
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, "credit", "2026-11-02", 1,
        [("2026-11-11", 11, 2026), ("2027-01-11", 1, 2027)],  # number 2 > total 1
    )
    with caplog.at_level(logging.INFO):
        seeded.upgrade_to_004()
    rows = _by_id(seeded.installments())
    assert rows[ids[0]][2:] == ("2026-11-11", 10, 2026)
    assert rows[ids[1]][2:] == ("2027-01-11", 1, 2027)
    assert str(ids[1]) in caplog.text


def test_expense_without_card_row_is_skipped_and_logged(
    seeded: SeededDb, caplog: pytest.LogCaptureFixture
) -> None:
    seeded.add_card_method_without_card(20)
    ids = seeded.add_expense(
        7, 20, "credit", "2026-11-02", 1, [("2026-11-11", 11, 2026)]
    )
    before = seeded.installments()
    with caplog.at_level(logging.INFO):
        seeded.upgrade_to_004()
    assert seeded.installments() == before
    assert str(ids[0]) in caplog.text or "7" in caplog.text


def test_fresh_upgrade_through_003_and_004_gives_new_rule_data(
    tmp_path: Path,
) -> None:
    """003 already writes the new rule on a fresh chain; 004 is then a no-op."""
    path = tmp_path / "fresh.db"
    config = build_alembic_config(f"sqlite:///{path}")
    command.upgrade(config, "002")
    db = SeededDb(path=path, config=config)
    db.seed_base()
    db.add_card(10, closing_day=3, due_day=11)
    ids = db.add_expense(
        1, 10, "credit", "2026-11-02", 1, [("2026-12-11", 12, 2026)]
    )
    command.upgrade(config, "003")
    after_003 = db.installments()
    command.upgrade(config, "004")
    assert db.installments() == after_003
    assert _by_id(after_003)[ids[0]][2:] == ("2026-11-11", 10, 2026)


def test_downgrade_of_004_is_a_data_noop(seeded: SeededDb) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    seeded.add_expense(
        1, 10, "credit", "2026-11-02", 1, [("2026-11-11", 11, 2026)]
    )
    seeded.upgrade_to_004()
    after_upgrade = seeded.installments()
    seeded.downgrade_to_003()
    assert seeded.installments() == after_upgrade


# --- property: idempotence and id set --------------------------------------


@st.composite
def credit_expenses(draw: st.DrawFn) -> list[tuple[int, int, date, int]]:
    """Generate (closing_day, due_day, purchase_date, installments) tuples."""
    count = draw(st.integers(min_value=1, max_value=3))
    return [
        (
            draw(st.integers(1, 31)),
            draw(st.integers(1, 31)),
            date(2025, 1, 1) + timedelta(days=draw(st.integers(0, 1500))),
            draw(st.integers(1, 6)),
        )
        for _ in range(count)
    ]


def _seed_generated(db: SeededDb, specs: list[tuple[int, int, date, int]]) -> None:
    for index, (closing, due, purchase, total) in enumerate(specs, start=1):
        db.add_card(100 + index, closing_day=closing, due_day=due)
        stored: list[Stored] = []
        for n in range(total):
            when = purchase + timedelta(days=30 * n)
            stored.append((when.isoformat(), purchase.month, purchase.year))
        db.add_expense(
            index, 100 + index, "credit", purchase.isoformat(), total, stored
        )


@pytest.fixture(scope="module")
def template_003(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Seeded revision-003 database file, copied per Hypothesis example (speed)."""
    return _build_db(tmp_path_factory.mktemp("tpl004")).path


def _copy_db(template: Path, directory: Path) -> SeededDb:
    """Return a SeededDb over a private copy of `template` inside `directory`."""
    path = directory / template.name
    shutil.copyfile(template, path)
    return SeededDb(path=path, config=build_alembic_config(f"sqlite:///{path}"))


@settings(max_examples=15, deadline=None)
@given(specs=credit_expenses())
def test_property_004_twice_equals_once_and_ids_unchanged(
    template_003: Path,
    specs: list[tuple[int, int, date, int]],
) -> None:
    # A fresh temp dir per example keeps examples independent (no fixture reuse).
    # The seeded 003 schema is copied from a module template instead of being
    # re-migrated per example (speed); each example still owns its own file.
    # ignore_cleanup_errors: on Windows the SQLite file may still be held by an
    # undisposed Alembic engine, which would mask the real failure with a
    # PermissionError during cleanup.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        db = _copy_db(template_003, Path(directory))
        _seed_generated(db, specs)
        ids_before = [row[0] for row in db.installments()]
        db.upgrade_to_004()
        once = db.installments()
        db.downgrade_to_003()
        db.upgrade_to_004()
        assert db.installments() == once
        assert [row[0] for row in once] == ids_before
