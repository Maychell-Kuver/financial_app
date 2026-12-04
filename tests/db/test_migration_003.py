"""Migration 003 tests - recalculate credit card schedule in place.

The database is built at revision 002 through Alembic, seeded with raw SQL
(the pre-fix, wrong data), then upgraded to 003. Expected values are fixed
literals so the rule is pinned independently of `core`.

Covers: recalculation of credit expenses with purchase_date, untouched
non-credit / purchase-less rows, id and payment preservation, idempotence,
skip-and-log of unusable rows, and a no-op downgrade.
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


def _month_of(due_date: str) -> tuple[int, int]:
    return int(due_date[5:7]), int(due_date[0:4])


@dataclass
class SeededDb:
    """Raw-SQL seeder over a database sitting at revision 002."""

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
        ref: tuple[int, int],
        total: int,
        stored_due: list[str],
    ) -> list[int]:
        """Insert an expense with one installment per stored due date.

        Returns installment ids. Competence is backfilled from the stored
        due date, exactly as migration 002 does.
        """
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO expense (id, name, total_amount, purchase_date, "
                "ref_month, ref_year, person_id, category_id, "
                "payment_method_id, modality, total_installments) "
                "VALUES (?, 'e', 1000, ?, ?, ?, 1, 1, ?, ?, ?)",
                (expense_id, purchase_date, ref[0], ref[1], pm_id, modality, total),
            )
            return self._insert_installments(conn, expense_id, stored_due)

    def _insert_installments(
        self, conn: sqlite3.Connection, expense_id: int, due_dates: list[str]
    ) -> list[int]:
        ids: list[int] = []
        for number, due in enumerate(due_dates, start=1):
            month, year = _month_of(due)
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

    def upgrade_to_003(self) -> None:
        command.upgrade(self.config, "003")

    def downgrade_to_002(self) -> None:
        command.downgrade(self.config, "002")


def _build_db(directory: Path) -> SeededDb:
    path = directory / "mig003.db"
    config = build_alembic_config(f"sqlite:///{path}")
    command.upgrade(config, "002")
    db = SeededDb(path=path, config=config)
    db.seed_base()
    return db


@pytest.fixture
def seeded(tmp_path: Path) -> SeededDb:
    """Database at revision 002 with person, category and basic methods."""
    return _build_db(tmp_path)


def _by_id(rows: list[Row]) -> dict[int, Row]:
    return {row[0]: row for row in rows}


# --- recalculation of credit expenses --------------------------------------


def test_credit_single_installment_is_recalculated(seeded: SeededDb) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, "credit", "2026-11-10", (11, 2026), 1, ["2026-12-11"]
    )
    # Wrong stored competence (December) comes from the 002 backfill.
    seeded.upgrade_to_003()
    row = _by_id(seeded.installments())[ids[0]]
    assert row == (ids[0], 1, "2026-12-11", 11, 2026)


def test_credit_purchase_before_closing_gets_same_month_due(
    seeded: SeededDb,
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, "credit", "2026-11-01", (11, 2026), 2,
        ["2026-12-11", "2027-01-11"],
    )
    seeded.upgrade_to_003()
    rows = _by_id(seeded.installments())
    assert rows[ids[0]][2:] == ("2026-11-11", 10, 2026)
    assert rows[ids[1]][2:] == ("2026-12-11", 11, 2026)


def test_credit_due_day_not_after_closing_goes_to_following_month(
    seeded: SeededDb,
) -> None:
    seeded.add_card(10, closing_day=25, due_day=5)
    ids = seeded.add_expense(
        1, 10, "credit", "2026-11-10", (11, 2026), 3,
        ["2026-12-05", "2027-01-05", "2027-02-05"],
    )
    seeded.upgrade_to_003()
    rows = _by_id(seeded.installments())
    assert [rows[i][2:] for i in ids] == [
        ("2026-12-05", 10, 2026),
        ("2027-01-05", 11, 2026),
        ("2027-02-05", 12, 2026),
    ]


def test_credit_due_day_31_is_clamped_to_february(seeded: SeededDb) -> None:
    seeded.add_card(10, closing_day=3, due_day=31)
    ids = seeded.add_expense(
        1, 10, "credit", "2027-01-10", (1, 2027), 1, ["2027-02-01"]
    )
    # Closing Feb (day 10 > 3), due_day 31 > 3 so base is February -> clamp 28.
    seeded.upgrade_to_003()
    row = _by_id(seeded.installments())[ids[0]]
    assert row[2:] == ("2027-02-28", 1, 2027)


def test_credit_with_null_modality_on_card_is_treated_as_credit(
    seeded: SeededDb,
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, None, "2026-11-01", (11, 2026), 1, ["2026-12-11"]
    )
    seeded.upgrade_to_003()
    row = _by_id(seeded.installments())[ids[0]]
    assert row[2:] == ("2026-11-11", 10, 2026)


# --- rows that must stay untouched -----------------------------------------


def test_non_credit_and_purchase_less_rows_keep_stored_data(
    seeded: SeededDb,
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    seeded.add_expense(1, 1, None, "2026-11-01", (11, 2026), 1, ["2026-12-20"])
    seeded.add_expense(2, 2, None, "2026-11-01", (11, 2026), 1, ["2026-11-25"])
    seeded.add_expense(3, 3, None, None, (11, 2026), 1, ["2026-11-02"])
    seeded.add_expense(4, 10, "debit", "2026-11-01", (11, 2026), 1, ["2026-12-15"])
    seeded.add_expense(5, 10, "credit", None, (11, 2026), 1, ["2026-12-09"])
    before = seeded.installments()
    seeded.upgrade_to_003()
    assert seeded.installments() == before


# --- ids and payments -------------------------------------------------------


def test_installment_ids_and_payment_links_are_preserved(
    seeded: SeededDb,
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, "credit", "2026-11-01", (11, 2026), 2,
        ["2026-12-11", "2027-01-11"],
    )
    for installment_id in ids:
        seeded.add_payment(installment_id)
    ids_before = [row[0] for row in seeded.installments()]
    payments_before = seeded.payments()
    seeded.upgrade_to_003()
    assert [row[0] for row in seeded.installments()] == ids_before
    assert seeded.payments() == payments_before


# --- idempotence, skip and log, downgrade ----------------------------------


def test_running_003_twice_yields_identical_data(seeded: SeededDb) -> None:
    seeded.add_card(10, closing_day=25, due_day=5)
    seeded.add_expense(
        1, 10, "credit", "2026-11-10", (11, 2026), 3,
        ["2026-12-05", "2027-01-05", "2027-02-05"],
    )
    seeded.upgrade_to_003()
    first = seeded.installments()
    seeded.downgrade_to_002()
    seeded.upgrade_to_003()
    assert seeded.installments() == first


def test_installment_number_above_total_is_skipped_and_logged(
    seeded: SeededDb, caplog: pytest.LogCaptureFixture
) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    ids = seeded.add_expense(
        1, 10, "credit", "2026-11-01", (11, 2026), 1,
        ["2026-12-11", "2027-01-11"],  # second row has number 2 > total 1
    )
    with caplog.at_level(logging.INFO):
        seeded.upgrade_to_003()
    rows = _by_id(seeded.installments())
    assert rows[ids[0]][2:] == ("2026-11-11", 10, 2026)
    assert rows[ids[1]][2:] == ("2027-01-11", 1, 2027)
    assert str(ids[1]) in caplog.text


def test_expense_without_card_row_is_skipped_and_logged(
    seeded: SeededDb, caplog: pytest.LogCaptureFixture
) -> None:
    seeded.add_card_method_without_card(20)
    ids = seeded.add_expense(
        7, 20, "credit", "2026-11-01", (11, 2026), 1, ["2026-12-11"]
    )
    before = seeded.installments()
    with caplog.at_level(logging.INFO):
        seeded.upgrade_to_003()
    assert seeded.installments() == before
    assert str(ids[0]) in caplog.text or "7" in caplog.text


def test_downgrade_of_003_is_a_data_noop(seeded: SeededDb) -> None:
    seeded.add_card(10, closing_day=3, due_day=11)
    seeded.add_expense(
        1, 10, "credit", "2026-11-01", (11, 2026), 1, ["2026-12-11"]
    )
    seeded.upgrade_to_003()
    after_upgrade = seeded.installments()
    seeded.downgrade_to_002()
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
        stored = [
            (purchase + timedelta(days=30 * n)).isoformat() for n in range(total)
        ]
        db.add_expense(
            index, 100 + index, "credit", purchase.isoformat(),
            (purchase.month, purchase.year), total, stored,
        )


@pytest.fixture(scope="module")
def template_002(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Seeded revision-002 database file, copied per Hypothesis example (speed)."""
    return _build_db(tmp_path_factory.mktemp("tpl003")).path


def _copy_db(template: Path, directory: Path) -> SeededDb:
    """Return a SeededDb over a private copy of `template` inside `directory`."""
    path = directory / template.name
    shutil.copyfile(template, path)
    return SeededDb(path=path, config=build_alembic_config(f"sqlite:///{path}"))


@settings(max_examples=15, deadline=None)
@given(specs=credit_expenses())
def test_property_003_twice_equals_once_and_ids_unchanged(
    template_002: Path,
    specs: list[tuple[int, int, date, int]],
) -> None:
    # A fresh temp dir per example keeps examples independent (no fixture reuse).
    # The seeded 002 schema is copied from a module template instead of being
    # re-migrated per example (speed); each example still owns its own file.
    # ignore_cleanup_errors: on Windows the SQLite file may still be held by an
    # undisposed Alembic engine, which would mask the real failure with a
    # PermissionError during cleanup.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        db = _copy_db(template_002, Path(directory))
        _seed_generated(db, specs)
        ids_before = [row[0] for row in db.installments()]
        db.upgrade_to_003()
        once = db.installments()
        db.downgrade_to_002()
        db.upgrade_to_003()
        assert db.installments() == once
        assert [row[0] for row in once] == ids_before
