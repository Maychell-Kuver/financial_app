"""Shared credit-installment recalculation used by migrations 003 and 004.

Recomputes `due_date`, `reference_month` and `reference_year` with
`core.services.due_date.calculate_credit_schedule` for credit expenses that have
a `purchase_date`. Installment ids are never touched, so `payment.installment_id`
stays valid. Only differing values are written, which makes it idempotent.

Pix, boleto, cash, debit and credit without `purchase_date` are never selected
(they keep the competence backfilled by 002).

The core function is deliberately NOT frozen here: re-running the helper in a
later migration applies the current rule to data written by an older one.

Usage (inside a migration)::

    report = recalculate_credit_installments(op.get_bind(), logger)
"""

import json
import logging
from dataclasses import dataclass
from datetime import date
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from core.services.due_date import (
    CreditInstallmentSchedule,
    calculate_credit_schedule,
)

# Card expenses with a purchase date; modality NULL on a card counts as credit,
# like the expense form does. LEFT JOIN so card-less expenses can be logged.
_CREDIT_EXPENSES_SQL = sa.text(
    "SELECT e.id, e.purchase_date, e.ref_month, e.ref_year, "
    "e.total_installments, c.closing_day, c.due_day "
    "FROM expense e "
    "JOIN payment_method pm ON pm.id = e.payment_method_id "
    "LEFT JOIN card c ON c.payment_method_id = pm.id "
    "WHERE pm.type = 'card' "
    "AND (e.modality = 'credit' OR e.modality IS NULL) "
    "AND e.purchase_date IS NOT NULL "
    "ORDER BY e.id"
)

_INSTALLMENTS_SQL = sa.text(
    "SELECT id, number FROM installment WHERE expense_id = :expense_id "
    "ORDER BY number"
)

_UPDATE_SQL = sa.text(
    "UPDATE installment SET due_date = :due, reference_month = :month, "
    "reference_year = :year WHERE id = :id AND "
    "(due_date != :due OR reference_month != :month OR reference_year != :year)"
)


@dataclass
class RecalcReport:
    """Counters of what one recalculation pass did."""

    expenses_processed: int = 0
    installments_updated: int = 0
    skipped: int = 0


def _log_skip(
    logger: logging.Logger, event: str, reason: str, **values: Any
) -> None:
    logger.warning(json.dumps({"event": event, "reason": reason, **values}))


def _schedule_for(expense: Any) -> list[CreditInstallmentSchedule]:
    return calculate_credit_schedule(
        date.fromisoformat(expense.purchase_date),
        expense.ref_month,
        expense.ref_year,
        expense.total_installments,
        expense.closing_day,
        expense.due_day,
    )


def _update_installment(
    conn: Connection, installment_id: int, item: CreditInstallmentSchedule
) -> int:
    result = conn.execute(_UPDATE_SQL, {
        "id": installment_id,
        "due": item.due_date.isoformat(),
        "month": item.reference_month,
        "year": item.reference_year,
    })
    return result.rowcount or 0


def _apply_schedule(
    conn: Connection,
    logger: logging.Logger,
    expense: Any,
    schedule: list[CreditInstallmentSchedule],
    report: RecalcReport,
) -> None:
    rows = conn.execute(_INSTALLMENTS_SQL, {"expense_id": expense.id}).fetchall()
    for installment_id, number in rows:
        if number > len(schedule):
            report.skipped += 1
            _log_skip(
                logger,
                "migration_credit_recalc_skip",
                "installment number above total_installments",
                expense_id=expense.id,
                installment_id=installment_id,
                number=number,
                total_installments=expense.total_installments,
            )
            continue
        report.installments_updated += _update_installment(
            conn, installment_id, schedule[number - 1]
        )


def _recalculate_expense(
    conn: Connection, logger: logging.Logger, expense: Any, report: RecalcReport
) -> None:
    if expense.closing_day is None:
        report.skipped += 1
        _log_skip(
            logger,
            "migration_credit_recalc_skip",
            "expense has no card row",
            expense_id=expense.id,
        )
        return
    report.expenses_processed += 1
    _apply_schedule(conn, logger, expense, _schedule_for(expense), report)


def recalculate_credit_installments(
    connection: Connection, logger: logging.Logger
) -> RecalcReport:
    """Recompute due date and competence of credit installments in place.

    Idempotent: a second run writes nothing. Skipped rows are logged as JSON
    with their ids on `logger`.
    """
    report = RecalcReport()
    for expense in connection.execute(_CREDIT_EXPENSES_SQL).fetchall():
        _recalculate_expense(connection, logger, expense, report)
    return report
