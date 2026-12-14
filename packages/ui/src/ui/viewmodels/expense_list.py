"""InstallmentListViewModel — installments of a competence month as read-only rows.

The listing is **installment-centric** (Requirement 8.1): the table shows one
row per ``Installment`` grouped by **competence month**
(``reference_month``/``reference_year``) of the selected (year, month), NOT one
row per ``Expense``. So the 4th installment of a 6x purchase made in June
shows up in September. The due date column and the status still derive from
``due_date``.

The viewmodel reads installments via ``InstallmentRepository.list_by_reference_period``,
resolves the parent expenses in one query (``ExpenseRepository.list_by_ids``)
and the total paid per installment in one query
(``PaymentRepository.total_paid_for_installments``), then maps each to an
``InstallmentRow`` through the pure ``map_installment_to_row`` and
``classify_installment_status`` functions.

Serves Requirements 8.1–8.7. Qt-free and SQLAlchemy-import-free at the
viewmodel level (persistence only through ``db.repositories``).
"""

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session

from core.domain import Expense, Installment

from db.repositories import (
    ExpenseRepository,
    InstallmentRepository,
    PaymentRepository,
)

from ui.dto import InstallmentRow
from ui.formatting import centavos_to_reais_str, date_to_br


@dataclass(frozen=True)
class RefLookup:
    """id→name lookups for resolving row labels, built once from references.

    Example:
        >>> RefLookup(payment_methods={1: "Pix"}, categories={2: "Mercado"})
        RefLookup(payment_methods={1: 'Pix'}, categories={2: 'Mercado'})
    """

    payment_methods: dict[int, str]
    categories: dict[int, str]
    # Full id->name of every person, active or not, so inactive owners/debtors
    # still resolve (Req 7.4). Defaulted: callers may build RefLookup with two args.
    people: dict[int, str] = field(default_factory=dict)
    # Ids of categories with requires_debtor, so a missing debtor can be flagged.
    debtor_required_category_ids: frozenset[int] = frozenset()


_MISSING_DEBTOR_MARKER = "—"


def resolve_debtor_label(expense: Expense, refs: RefLookup) -> str:
    """Return the debtor cell text for an expense.

    A ``debtor_id`` always yields the person's name, whatever the category
    (split purchases carry debtors outside "Devem"). Without one, a category
    that requires a debtor yields "—" to expose inconsistent data; otherwise "".
    An id missing from the lookup also yields "—" instead of a blank.

    Example:
        >>> resolve_debtor_label(expense_without_debtor, refs)
        ''
    """
    if expense.debtor_id is not None:
        return refs.people.get(expense.debtor_id, _MISSING_DEBTOR_MARKER)
    if expense.category_id in refs.debtor_required_category_ids:
        return _MISSING_DEBTOR_MARKER
    return ""


def classify_installment_status(
    amount: int, total_paid: int, due_date: date, today: date
) -> str:
    """Classify an installment as 'Pago', 'Pendente' or 'Vencido' (Req 8.4).

    'Pago' when the total paid meets the amount (mirrors
    ``core.services.installment_status.is_paid``); otherwise 'Vencido' when the
    due date has passed, else 'Pendente'. Pure — no Qt, no DB.

    Example:
        >>> classify_installment_status(10_000, 10_000, date(2026, 10, 10), date(2026, 10, 5))
        'Pago'
    """
    if total_paid >= amount:
        return "Pago"
    return "Vencido" if due_date < today else "Pendente"


def map_installment_to_row(
    installment: Installment,
    expense: Expense,
    payment_method_label: str,
    category_label: str,
    total_paid: int,
    today: date,
    debtor_label: str = "",
    participant_label: str = "",
    person_label: str = "",
) -> InstallmentRow:
    """Map an installment + its parent expense to a display InstallmentRow.

    Pure: the caller resolves the labels and total paid and passes them in.
    The plan position renders as "n/total", the amount in pt-BR reais, the due
    date as DD/MM/YYYY, and the status via ``classify_installment_status``.
    ``participant_label`` names who holds a rateio part (see ``InstallmentRow``).
    """
    return InstallmentRow(
        name=expense.name,
        installment_label=f"{installment.number}/{expense.total_installments}",
        amount_display=centavos_to_reais_str(installment.amount),
        due_date_display=date_to_br(installment.due_date),
        payment_method_label=payment_method_label,
        category_label=category_label,
        status=classify_installment_status(
            installment.amount, total_paid, installment.due_date, today
        ),
        debtor_label=debtor_label,
        expense_id=expense.id,
        installment_id=installment.id,
        amount_cents=installment.amount,
        due_date=installment.due_date,
        installment_number=installment.number,
        group_id=expense.group_id,
        participant_label=participant_label,
        person_label=person_label,
    )


def resolve_person_label(expense: Expense, refs: RefLookup) -> str:
    """Return the "Pessoa" cell text: the debtor, else the owner.

    Keeps the "—" alert of ``resolve_debtor_label``: a category that requires a
    debtor but has none, or an id missing from the lookup, never falls back to
    the owner, so inconsistent data stays visible.

    Example:
        >>> resolve_person_label(expense_without_debtor, refs)  # owner is Ana
        'Ana'
    """
    if expense.debtor_id is None and expense.category_id in refs.debtor_required_category_ids:
        return _MISSING_DEBTOR_MARKER
    return resolve_participant_label(expense, refs)


def resolve_participant_label(expense: Expense, refs: RefLookup) -> str:
    """Who holds this expense's part: the debtor, else the owner (rateio only).

    Example:
        >>> resolve_participant_label(owner_part, refs)  # debtor_id is None
        'Maychell'
    """
    holder_id = expense.debtor_id if expense.debtor_id is not None else expense.person_id
    return refs.people.get(holder_id, _MISSING_DEBTOR_MARKER)


class InstallmentListViewModel:
    """Expose the installments due in a period as read-only InstallmentRows.

    Reads installments due in the (year, month), resolves their parent expenses
    and paid totals in two batch queries, then maps each to an ``InstallmentRow``.
    Returns [] (never None) for an empty period.
    """

    def __init__(self, session: Session, refs: RefLookup) -> None:
        self._session = session
        self._refs = refs

    def rows_for_period(
        self, year: int, month: int, *, today: date | None = None
    ) -> list[InstallmentRow]:
        """Return the InstallmentRows for every installment due in the period.

        ``today`` defaults to ``date.today()`` and is overridable so tests can
        assert a deterministic status classification.
        """
        today = today or date.today()
        installments = InstallmentRepository(
            self._session
        ).list_by_reference_period(year, month)
        if not installments:
            return []
        expenses = self._expenses_for(installments)
        paid_totals = self._paid_totals_for(installments)
        return [
            self._to_row(installment, expenses, paid_totals, today)
            for installment in installments
        ]

    def _expenses_for(
        self, installments: list[Installment]
    ) -> dict[int, Expense]:
        """Resolve the parent expenses of the installments in one query."""
        expense_ids = {inst.expense_id for inst in installments}
        return ExpenseRepository(self._session).list_by_ids(list(expense_ids))

    def _paid_totals_for(
        self, installments: list[Installment]
    ) -> dict[int, int]:
        """Resolve the total paid per installment in one query."""
        installment_ids = [inst.id for inst in installments]
        return PaymentRepository(self._session).total_paid_for_installments(
            installment_ids
        )

    def _to_row(
        self,
        installment: Installment,
        expenses: dict[int, Expense],
        paid_totals: dict[int, int],
        today: date,
    ) -> InstallmentRow:
        """Resolve the labels for one installment and map it to a row."""
        expense = expenses.get(installment.expense_id)
        if expense is None:
            expense = self._fallback_expense(installment)
        payment_method_label = self._refs.payment_methods.get(
            expense.payment_method_id, ""
        )
        category_label = self._refs.categories.get(expense.category_id, "")
        total_paid = paid_totals.get(installment.id, 0)
        return map_installment_to_row(
            installment,
            expense,
            payment_method_label,
            category_label,
            total_paid,
            today,
            debtor_label=resolve_debtor_label(expense, self._refs),
            participant_label=resolve_participant_label(expense, self._refs),
            person_label=resolve_person_label(expense, self._refs),
        )

    def _fallback_expense(self, installment: Installment) -> Expense:
        """Return a placeholder expense when the parent is missing.

        Should not happen under the schema's FK constraints, but keeps the row
        mapping total instead of crashing on an orphaned installment.
        """
        return Expense(
            name="",
            total_amount=0,
            ref_month=1,
            ref_year=2000,
            person_id=0,
            category_id=0,
            payment_method_id=0,
            total_installments=installment.number,
        )
