"""DebtorReportViewModel — what each debtor owes in a competence month.

Sums the month's installments (competence month, like the donut) of every
expense that has a ``debtor_id``; expenses without a debtor are the owner's own
part and are left out. The paid amount of an installment is capped at its
amount, so an overpayment never produces a negative open balance.
Qt-free; persistence only through ``db.repositories``.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from db.repositories import ExpenseRepository, InstallmentRepository, PaymentRepository

from ui.formatting import centavos_to_reais_str

_UNKNOWN_DEBTOR_LABEL = "Sem nome"
_TOTALS_LABEL = "Total"


@dataclass(frozen=True)
class DebtorRow:
    """One table row: a debtor (or the totals) with centavos and display texts.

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

    @classmethod
    def build(cls, name: str, total: int, paid: int) -> "DebtorRow":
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
        """Return total / paid / open per debtor for the competence month."""
        totals, paid = self._sum_by_debtor(year, month)
        rows = [
            DebtorRow.build(self._name_of(debtor_id), totals[debtor_id], paid[debtor_id])
            for debtor_id in totals
        ]
        rows.sort(key=lambda row: -row.open_cents)
        return DebtorReport(rows=rows, totals=self._totals_row(rows))

    def _sum_by_debtor(
        self, year: int, month: int
    ) -> tuple[dict[int, int], dict[int, int]]:
        """Return (total, paid) in centavos keyed by debtor id."""
        installments = InstallmentRepository(self._session).list_by_reference_period(
            year, month
        )
        expense_ids = list({inst.expense_id for inst in installments})
        expenses = ExpenseRepository(self._session).list_by_ids(expense_ids)
        paid_by_installment = PaymentRepository(self._session).total_paid_for_installments(
            [inst.id for inst in installments if inst.id is not None]
        )
        totals: dict[int, int] = {}
        paid: dict[int, int] = {}
        for inst in installments:
            expense = expenses.get(inst.expense_id)
            if expense is None or expense.debtor_id is None:
                continue
            debtor_id = expense.debtor_id
            totals[debtor_id] = totals.get(debtor_id, 0) + inst.amount
            capped = min(paid_by_installment.get(inst.id, 0), inst.amount)
            paid[debtor_id] = paid.get(debtor_id, 0) + capped
        return totals, paid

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
