"""Backfill payments for immediate-payment installments (migration 007).

The expense form now registers a Payment right after the Installment when the
payment method settles at once (cash, Vale, debit card, pix; see
``core.services.auto_payment``). This helper applies the same rule to rows saved
before that change: installments with no payment get one, dated on the expense
``purchase_date`` (or the installment ``due_date``) for the full amount.

Installments that already have any payment (even partial) are never touched,
which also makes a second run write nothing.

The core rule is deliberately NOT frozen here, like ``_credit_recalc``.

Usage (inside a migration)::

    report = backfill_auto_payments(op.get_bind(), logger)
"""

import json
import logging
from dataclasses import dataclass
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from core.services.auto_payment import is_auto_paid

# Installments without any payment, with what the rule needs from the expense.
_UNPAID_SQL = sa.text(
    "SELECT i.id, i.amount, i.due_date, i.reference_month, i.reference_year, "
    "e.id AS expense_id, e.purchase_date, e.ref_month, e.ref_year, "
    "e.modality, e.total_installments, pm.type AS method_type "
    "FROM installment i "
    "JOIN expense e ON e.id = i.expense_id "
    "JOIN payment_method pm ON pm.id = e.payment_method_id "
    "WHERE NOT EXISTS (SELECT 1 FROM payment p WHERE p.installment_id = i.id) "
    "ORDER BY i.id"
)

_INSERT_SQL = sa.text(
    "INSERT INTO payment (installment_id, date, amount) "
    "VALUES (:installment_id, :date, :amount)"
)


@dataclass
class BackfillReport:
    """Counters of what one backfill pass did."""

    payments_created: int = 0
    skipped: int = 0


def _log_skip(logger: logging.Logger, row: Any, reason: str) -> None:
    logger.warning(json.dumps({
        "event": "migration_auto_payment_skip",
        "reason": reason,
        "installment_id": row.id,
        "expense_id": row.expense_id,
        "payment_method_type": row.method_type,
    }))


def _should_pay(row: Any) -> bool:
    return is_auto_paid(
        row.method_type,
        row.modality,
        row.total_installments,
        (row.reference_month, row.reference_year),
        (row.ref_month, row.ref_year),
    )


def _insert_payment(conn: Connection, row: Any) -> None:
    conn.execute(_INSERT_SQL, {
        "installment_id": row.id,
        "date": row.purchase_date or row.due_date,
        "amount": row.amount,
    })


def backfill_auto_payments(
    connection: Connection, logger: logging.Logger
) -> BackfillReport:
    """Create the missing payments of immediate-payment installments.

    Idempotent: installments that already have a payment are not selected.
    Rows of an unknown payment method type are skipped and logged as JSON.
    """
    report = BackfillReport()
    for row in connection.execute(_UNPAID_SQL).fetchall():
        try:
            pay = _should_pay(row)
        except ValueError:
            report.skipped += 1
            _log_skip(logger, row, "unknown payment method type")
            continue
        if pay:
            _insert_payment(connection, row)
            report.payments_created += 1
    return report
