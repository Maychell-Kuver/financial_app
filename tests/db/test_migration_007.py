"""Migration 007 tests - backfill payments for immediate-payment expenses.

The database is built at revision 006 and seeded with raw SQL, so every
installment starts with no payment. Upgrading to 007 must create the payments
that the save path now writes automatically (cash, voucher, debit, pix; pix with
several installments pays only the reference-month one).

Covers: backfill per method, date fallback, pix reference-month rule, untouched
boleto/credit, installments that already have payments (also partial),
idempotence and a no-op downgrade.
"""

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from db.bootstrap import build_alembic_config

PaymentRow = tuple[int, str, int]  # installment_id, date, amount


@dataclass
class SeededDb:
    """Raw-SQL seeder over a database sitting at revision 006."""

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
                "INSERT INTO category (id, name, requires_debtor) VALUES (1, 'G', 0)"
            )
            conn.execute(
                "INSERT INTO payment_method (id, name, type) VALUES "
                "(1, 'Pix', 'pix'), (2, 'Boleto', 'boleto'), (3, 'Dinheiro', 'cash'),"
                " (4, 'Cartao', 'card'), (5, 'Alelo', 'voucher')"
            )

    def add_expense(
        self,
        expense_id: int,
        pm_id: int,
        *,
        modality: str | None = None,
        purchase_date: str | None = "2026-11-10",
        dues: tuple[str, ...] = ("2026-11-10",),
    ) -> list[int]:
        """Insert an expense (ref Nov/2026) with one 100-centavo installment per due.

        Installment competence is the due date's month, like non-credit saves.
        """
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO expense (id, name, total_amount, purchase_date, "
                "ref_month, ref_year, person_id, category_id, payment_method_id, "
                "modality, total_installments) "
                "VALUES (?, 'e', 100, ?, 11, 2026, 1, 1, ?, ?, ?)",
                (expense_id, purchase_date, pm_id, modality, len(dues)),
            )
            return [self._add_installment(conn, expense_id, n, due)
                    for n, due in enumerate(dues, start=1)]

    def _add_installment(
        self, conn: sqlite3.Connection, expense_id: int, number: int, due: str
    ) -> int:
        cur = conn.execute(
            "INSERT INTO installment (expense_id, number, amount, due_date, "
            "reference_month, reference_year) VALUES (?, ?, 100, ?, ?, ?)",
            (expense_id, number, due, int(due[5:7]), int(due[:4])),
        )
        return int(cur.lastrowid)

    def add_payment(self, installment_id: int, amount: int = 100) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO payment (installment_id, date, amount) "
                "VALUES (?, '2026-01-01', ?)",
                (installment_id, amount),
            )

    def payments(self) -> list[PaymentRow]:
        with self.connect() as conn:
            return conn.execute(
                "SELECT installment_id, date, amount FROM payment "
                "ORDER BY installment_id, id"
            ).fetchall()

    def upgrade(self) -> None:
        command.upgrade(self.config, "007")


@pytest.fixture
def seeded(tmp_path: Path) -> SeededDb:
    path = tmp_path / "mig007.db"
    config = build_alembic_config(f"sqlite:///{path}")
    command.upgrade(config, "006")
    db = SeededDb(path=path, config=config)
    db.seed_base()
    return db


@pytest.mark.parametrize("pm_id", [1, 3, 5])
def test_pix_cash_and_voucher_get_a_payment_on_the_purchase_date(
    seeded: SeededDb, pm_id: int
) -> None:
    ids = seeded.add_expense(1, pm_id, dues=("2026-11-12",))
    seeded.upgrade()
    assert seeded.payments() == [(ids[0], "2026-11-10", 100)]


def test_debit_card_gets_a_payment(seeded: SeededDb) -> None:
    ids = seeded.add_expense(1, 4, modality="debit")
    seeded.upgrade()
    assert seeded.payments() == [(ids[0], "2026-11-10", 100)]


def test_payment_date_falls_back_to_the_due_date(seeded: SeededDb) -> None:
    ids = seeded.add_expense(1, 1, purchase_date=None, dues=("2026-11-20",))
    seeded.upgrade()
    assert seeded.payments() == [(ids[0], "2026-11-20", 100)]


def test_pix_installments_pay_only_the_reference_month(seeded: SeededDb) -> None:
    ids = seeded.add_expense(1, 1, dues=("2026-11-10", "2026-12-10", "2027-01-10"))
    seeded.upgrade()
    assert seeded.payments() == [(ids[0], "2026-11-10", 100)]


def test_boleto_and_credit_stay_pending(seeded: SeededDb) -> None:
    seeded.add_expense(1, 2, purchase_date=None)
    seeded.add_expense(2, 4, modality="credit")
    seeded.add_expense(3, 4, modality=None)
    seeded.upgrade()
    assert seeded.payments() == []


def test_installment_with_a_payment_is_not_touched(seeded: SeededDb) -> None:
    full, partial = seeded.add_expense(1, 3), seeded.add_expense(2, 3)
    seeded.add_payment(full[0], 100)
    seeded.add_payment(partial[0], 40)
    seeded.upgrade()
    assert seeded.payments() == [(full[0], "2026-01-01", 100), (partial[0], "2026-01-01", 40)]


def test_second_run_writes_nothing(seeded: SeededDb) -> None:
    seeded.add_expense(1, 1, dues=("2026-11-10", "2026-12-10"))
    seeded.upgrade()
    first = seeded.payments()
    command.downgrade(seeded.config, "006")
    seeded.upgrade()
    assert seeded.payments() == first


def test_downgrade_keeps_the_payments(seeded: SeededDb) -> None:
    seeded.add_expense(1, 3)
    seeded.upgrade()
    command.downgrade(seeded.config, "006")
    assert len(seeded.payments()) == 1
