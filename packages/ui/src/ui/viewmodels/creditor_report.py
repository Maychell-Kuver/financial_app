"""CreditorReportViewModel — what the user still owes, grouped by creditor.

Lists the open installments (those whose payments sum to less than their
amount) of every expense that has a ``creditor_id``, whatever their month, or
only one competence month when asked. A creditor without any open installment
is left out. Rows go biggest open amount first. Qt-free; persistence only
through ``db.repositories``.
"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from core.domain import Expense, Installment
from db.repositories import (
    ExpenseRepository,
    InstallmentRepository,
    PaymentRepository,
    PersonRepository,
)
from ui.formatting import centavos_to_reais_str
from ui.viewmodels.debtor_report import _expense_label

_UNKNOWN_CREDITOR_LABEL = "Sem nome"


@dataclass(frozen=True)
class CreditorInstallmentRow:
    """One open installment listed under a creditor.

    Example:
        >>> CreditorInstallmentRow.build(5, "Moto 2/3", date(2037, 2, 11), 30_000).open_display
        'R$ 300,00'
    """

    installment_id: int
    label: str
    due_date: date
    open_cents: int
    open_display: str

    @classmethod
    def build(
        cls, installment_id: int, label: str, due_date: date, open_cents: int
    ) -> "CreditorInstallmentRow":
        return cls(
            installment_id, label, due_date, open_cents, centavos_to_reais_str(open_cents)
        )


@dataclass(frozen=True)
class CreditorRow:
    """One creditor: the open total, how many installments, and how to pay."""

    creditor_id: int
    name: str
    payment_info: str
    open_cents: int
    open_display: str
    open_count: int
    next_due: date
    installments: tuple[CreditorInstallmentRow, ...]


@dataclass(frozen=True)
class CreditorReport:
    """Rows ordered by largest open amount; ``total_open_cents`` sums them all."""

    rows: list[CreditorRow]
    total_open_cents: int


class CreditorReportViewModel:
    """Build the "Em aberto" report.

    Example:
        >>> CreditorReportViewModel(session).report().rows[0].name
        'Matheus'
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def report(self, year: int | None = None, month: int | None = None) -> CreditorReport:
        """Open installments per creditor; with ``year`` and ``month``, only that competence.

        Raises:
            ValueError: only one of ``year`` and ``month`` was given.
        """
        if (year is None) != (month is None):
            raise ValueError(
                f"year and month must be given together: year={year!r}, month={month!r}"
            )
        by_creditor = self._rows_by_creditor(year, month)
        rows = [self._creditor_row(cid, items) for cid, items in by_creditor.items()]
        rows.sort(key=lambda row: (-row.open_cents, row.name))
        return CreditorReport(rows, sum(row.open_cents for row in rows))

    def _rows_by_creditor(
        self, year: int | None, month: int | None
    ) -> dict[int, list[CreditorInstallmentRow]]:
        installments = InstallmentRepository(self._session).list_open_creditor_installments()
        if year is not None:
            installments = [
                i for i in installments
                if (i.reference_year, i.reference_month) == (year, month)
            ]
        expenses = ExpenseRepository(self._session).list_by_ids(
            list({i.expense_id for i in installments})
        )
        paid = PaymentRepository(self._session).total_paid_for_installments(
            [i.id for i in installments if i.id is not None]
        )
        grouped: dict[int, list[CreditorInstallmentRow]] = {}
        for inst in installments:
            expense = expenses[inst.expense_id]
            grouped.setdefault(expense.creditor_id, []).append(
                _installment_row(expense, inst, paid.get(inst.id, 0))
            )
        return grouped

    def _creditor_row(
        self, creditor_id: int, items: list[CreditorInstallmentRow]
    ) -> CreditorRow:
        ordered = tuple(sorted(items, key=lambda i: (i.due_date, i.label)))
        person = PersonRepository(self._session).get_person(creditor_id)
        total = sum(item.open_cents for item in ordered)
        return CreditorRow(
            creditor_id=creditor_id,
            name=person.name if person else _UNKNOWN_CREDITOR_LABEL,
            payment_info=person.payment_info if person else "",
            open_cents=total,
            open_display=centavos_to_reais_str(total),
            open_count=len(ordered),
            next_due=ordered[0].due_date,
            installments=ordered,
        )


def _installment_row(
    expense: Expense, installment: Installment, paid: int
) -> CreditorInstallmentRow:
    """The open part of one installment, labelled 'name n/total'."""
    return CreditorInstallmentRow.build(
        installment.id,
        _expense_label(expense, installment),
        installment.due_date,
        installment.amount - paid,
    )
