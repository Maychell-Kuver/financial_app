"""DebtorReportViewModel — what each debtor owes in a competence month.

Sums the month's installments (competence month, like the donut) of every
expense that has a ``debtor_id``; expenses without a debtor are the owner's own
part and are left out. The paid amount of an installment is capped at its
amount, so an overpayment never produces a negative open balance.
Qt-free; persistence only through ``db.repositories``.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from core.domain import Expense, Installment

from db.repositories import ExpenseRepository, InstallmentRepository, PaymentRepository

from ui.formatting import centavos_to_reais_str

_UNKNOWN_DEBTOR_LABEL = "Sem nome"
_TOTALS_LABEL = "Total"


def _expense_label(expense: Expense, installment: Installment) -> str:
    """The expense name, plus ``number/total`` when it is a plan of several installments.

    Example:
        >>> _expense_label(airbnb_in_5, second_installment)
        'Airbnb 2/5'
    """
    if expense.total_installments <= 1:
        return expense.name
    return f"{expense.name} {installment.number}/{expense.total_installments}"


@dataclass(frozen=True)
class DebtorExpenseRow:
    """One expense (an installment of the month) listed under a debtor.

    ``label`` is the expense name, plus ``number/total`` for a plan.

    Example:
        >>> DebtorExpenseRow.build("Airbnb 2/5", 30_000, 10_000).open_display
        'R$ 200,00'
    """

    label: str
    total_cents: int
    paid_cents: int
    open_cents: int
    total_display: str
    paid_display: str
    open_display: str

    @classmethod
    def build(cls, label: str, total: int, paid: int) -> "DebtorExpenseRow":
        """Create a row; the open amount is ``total - paid``."""
        open_cents = total - paid
        return cls(
            label,
            total,
            paid,
            open_cents,
            centavos_to_reais_str(total),
            centavos_to_reais_str(paid),
            centavos_to_reais_str(open_cents),
        )


@dataclass(frozen=True)
class DebtorRow:
    """One table row: a debtor (or the totals) with centavos and display texts.

    ``expenses`` are what the debtor owes in the month (empty for the totals
    row); ``debtor_id`` identifies the person (None for the totals row).

    Example:
        >>> DebtorRow.build("Bruno", 30_000, 10_000).open_display
        'R$ 200,00'
    """

    debtor_name: str
    total_cents: int
    paid_cents: int
    open_cents: int
    total_display: str
    paid_display: str
    open_display: str
    debtor_id: int | None = None
    expenses: tuple[DebtorExpenseRow, ...] = ()

    @classmethod
    def build(
        cls,
        name: str,
        total: int,
        paid: int,
        debtor_id: int | None = None,
        expenses: tuple[DebtorExpenseRow, ...] = (),
    ) -> "DebtorRow":
        """Create a row; the open amount is ``total - paid``."""
        open_cents = total - paid
        return cls(
            name,
            total,
            paid,
            open_cents,
            centavos_to_reais_str(total),
            centavos_to_reais_str(paid),
            centavos_to_reais_str(open_cents),
            debtor_id,
            expenses,
        )


@dataclass(frozen=True)
class DebtorReport:
    """Rows ordered by largest open amount; ``totals`` is None without rows."""

    rows: list[DebtorRow]
    totals: DebtorRow | None


class DebtorReportViewModel:
    """Build the month's per-debtor report.

    ``person_names`` maps every person id to its name. Example:
        >>> DebtorReportViewModel(session, {2: "Bruno"}).report_for_period(2026, 11).rows
        [DebtorRow(debtor_name='Bruno', ...)]
    """

    def __init__(self, session: Session, person_names: dict[int, str]) -> None:
        self._session = session
        self._person_names = person_names

    def report_for_period(self, year: int, month: int) -> DebtorReport:
        """Return total / paid / open per debtor, with the expenses behind each."""
        by_debtor = self._expenses_by_debtor(year, month)
        rows = [self._debtor_row(debtor_id, items) for debtor_id, items in by_debtor.items()]
        rows.sort(key=lambda row: -row.open_cents)
        return DebtorReport(rows=rows, totals=self._totals_row(rows))

    def _debtor_row(self, debtor_id: int, items: list[DebtorExpenseRow]) -> DebtorRow:
        """One debtor's row: the sums of its expenses, which go biggest-open first."""
        ordered = sorted(items, key=lambda item: (-item.open_cents, item.label))
        total = sum(item.total_cents for item in ordered)
        paid = sum(item.paid_cents for item in ordered)
        return DebtorRow.build(
            self._name_of(debtor_id), total, paid, debtor_id, tuple(ordered)
        )

    def _expenses_by_debtor(
        self, year: int, month: int
    ) -> dict[int, list[DebtorExpenseRow]]:
        """The month's installments of expenses with a debtor, keyed by debtor id."""
        installments = InstallmentRepository(self._session).list_by_reference_period(
            year, month
        )
        expense_ids = list({inst.expense_id for inst in installments})
        expenses = ExpenseRepository(self._session).list_by_ids(expense_ids)
        paid_by_installment = PaymentRepository(self._session).total_paid_for_installments(
            [inst.id for inst in installments if inst.id is not None]
        )
        grouped: dict[int, list[DebtorExpenseRow]] = {}
        for inst in installments:
            expense = expenses.get(inst.expense_id)
            if expense is None or expense.debtor_id is None:
                continue
            # An overpayment never makes the open amount negative.
            paid = min(paid_by_installment.get(inst.id, 0), inst.amount)
            row = DebtorExpenseRow.build(_expense_label(expense, inst), inst.amount, paid)
            grouped.setdefault(expense.debtor_id, []).append(row)
        return grouped

    def _name_of(self, debtor_id: int) -> str:
        """Name of the person, or a placeholder when the id is unknown."""
        return self._person_names.get(debtor_id, _UNKNOWN_DEBTOR_LABEL)

    @staticmethod
    def _totals_row(rows: list[DebtorRow]) -> DebtorRow | None:
        """Sum of every row, or None when there are no debtors."""
        if not rows:
            return None
        total = sum(row.total_cents for row in rows)
        paid = sum(row.paid_cents for row in rows)
        return DebtorRow.build(_TOTALS_LABEL, total, paid)
