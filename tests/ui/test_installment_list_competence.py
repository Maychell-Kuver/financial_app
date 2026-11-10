"""Tests for the listing grouped by competence month (credit-card-competence-month-fix).

Requirements 2.3 and 3.4: ``InstallmentListViewModel.rows_for_period`` groups
installments by ``reference_month``/``reference_year`` (competence), while the
due date column and the status (Pago, Pendente, Vencido) still derive from
``due_date``.

RED on unfixed code: ``Installment`` has no competence fields and the
viewmodel queries by due month.
"""

from datetime import date

from sqlalchemy.orm import Session

from core.domain import Expense, Installment, Payment

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PaymentRepository,
    PersonRepository,
)

from ui.viewmodels.expense_list import InstallmentListViewModel, RefLookup

# (due_date, competence month, competence year) of a 6x June credit purchase
# whose invoices fall due one month after each competence month.
_SIX_X_JUNE_PLAN: list[tuple[date, int, int]] = [
    (date(2026, 7, 10), 6, 2026),
    (date(2026, 8, 10), 7, 2026),
    (date(2026, 9, 10), 8, 2026),
    (date(2026, 10, 10), 9, 2026),
    (date(2026, 11, 10), 10, 2026),
    (date(2026, 12, 10), 11, 2026),
]


def _empty_refs() -> RefLookup:
    return RefLookup(payment_methods={}, categories={})


def _seed_credit_expense(
    session: Session, plan: list[tuple[date, int, int]]
) -> int:
    """Persist a card expense with one installment per plan entry; return its id."""
    person_id = PersonRepository(session).add(name="Sueli")
    category_id = CategoryRepository(session).add(name="Viagem", requires_debtor=False)
    pm_id = PaymentMethodRepository(session).add(name="Nubank", type="card")
    expense = ExpenseRepository(session).add(
        Expense(
            name="Airbnb Chalé",
            total_amount=10_000 * len(plan),
            ref_month=6,
            ref_year=2026,
            person_id=person_id,
            category_id=category_id,
            payment_method_id=pm_id,
            total_installments=len(plan),
        )
    )
    repo = InstallmentRepository(session)
    for number, (due, ref_month, ref_year) in enumerate(plan, start=1):
        repo.add(
            Installment(
                expense_id=expense.id,
                number=number,
                amount=10_000,
                due_date=due,
                reference_month=ref_month,
                reference_year=ref_year,
            )
        )
    session.flush()
    return expense.id


def test_fourth_installment_of_6x_june_purchase_is_listed_in_september(
    session: Session,
) -> None:
    """Competence of installment 4 is September, though it falls due in October."""
    _seed_credit_expense(session, _SIX_X_JUNE_PLAN)
    view_model = InstallmentListViewModel(session, _empty_refs())

    september = view_model.rows_for_period(2026, 9, today=date(2026, 9, 1))
    october = view_model.rows_for_period(2026, 10, today=date(2026, 9, 1))

    assert [row.installment_label for row in september] == ["4/6"]
    assert [row.due_date_display for row in september] == ["10/10/2026"]
    assert [row.installment_label for row in october] == ["5/6"]


def test_each_competence_month_shows_exactly_its_own_installment(
    session: Session,
) -> None:
    _seed_credit_expense(session, _SIX_X_JUNE_PLAN)
    view_model = InstallmentListViewModel(session, _empty_refs())

    for competence_month, expected_number in [(6, 1), (7, 2), (8, 3), (9, 4), (10, 5), (11, 6)]:
        rows = view_model.rows_for_period(2026, competence_month, today=date(2026, 1, 1))
        assert [row.installment_label for row in rows] == [f"{expected_number}/6"]


def test_due_month_with_no_competence_match_is_empty(session: Session) -> None:
    """Installment 1 is due in July but its competence is June: July lists installment 2 only."""
    _seed_credit_expense(session, _SIX_X_JUNE_PLAN)
    view_model = InstallmentListViewModel(session, _empty_refs())

    july = view_model.rows_for_period(2026, 7, today=date(2026, 1, 1))

    assert [row.installment_label for row in july] == ["2/6"]


def test_due_date_column_and_status_still_come_from_due_date(
    session: Session,
) -> None:
    """Listed in September by competence, but 'Vencido' because due_date passed."""
    _seed_credit_expense(session, [(date(2026, 9, 5), 8, 2026)])
    view_model = InstallmentListViewModel(session, _empty_refs())

    rows = view_model.rows_for_period(2026, 8, today=date(2026, 9, 20))

    assert len(rows) == 1
    assert rows[0].due_date_display == "05/09/2026"
    assert rows[0].status == "Vencido"


def test_status_pendente_when_due_date_is_still_ahead(session: Session) -> None:
    """Competence already past, due date ahead: status is 'Pendente'."""
    _seed_credit_expense(session, [(date(2026, 12, 11), 11, 2026)])
    view_model = InstallmentListViewModel(session, _empty_refs())

    rows = view_model.rows_for_period(2026, 11, today=date(2026, 11, 30))

    assert [row.status for row in rows] == ["Pendente"]


def test_status_pago_when_total_paid_meets_amount(session: Session) -> None:
    expense_id = _seed_credit_expense(session, [(date(2026, 12, 11), 11, 2026)])
    installment = InstallmentRepository(session).list_by_expense(expense_id)[0]
    PaymentRepository(session).add(
        Payment(installment_id=installment.id, date=date(2026, 12, 11), amount=10_000)
    )
    session.flush()
    view_model = InstallmentListViewModel(session, _empty_refs())

    rows = view_model.rows_for_period(2026, 11, today=date(2027, 1, 1))

    assert [row.status for row in rows] == ["Pago"]


def test_period_without_competence_installments_returns_empty_list(
    session: Session,
) -> None:
    _seed_credit_expense(session, _SIX_X_JUNE_PLAN)
    view_model = InstallmentListViewModel(session, _empty_refs())

    assert view_model.rows_for_period(2026, 1) == []
