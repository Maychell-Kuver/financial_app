"""Tests for the installment-centric listing (Requirement 8, reworked).

The listing is **installment-centric**: one row per `Installment` whose
`due_date` falls inside the selected (year, month), NOT one row per `Expense`.
A 6x purchase made in June shows its 4th installment in October. Each row
carries the expense name, the plan position ("n/total"), the installment
amount in pt-BR reais, the due date in DD/MM/YYYY, resolved labels and a status
classified from the total paid vs. the installment amount.

Covers:
- `classify_installment_status` — pure (pago/pendente/vencido).
- `map_installment_to_row` — pure mapping to InstallmentRow.
- `InstallmentListViewModel.rows_for_period` — integration over a migrated DB.

This file replaces the old ``test_expense_list_vm.py`` and
``test_map_expense_to_row.py``, which tested the removed expense-centric
listing (``ExpenseListViewModel`` / ``map_expense_to_row``). The contract
changed because Requirement 8 was reworked to list by installment due date.
"""

from datetime import date

from sqlalchemy.orm import Session

from core.domain import Expense, Installment, Payment

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.dto import InstallmentRow
from ui.viewmodels.expense_list import (
    InstallmentListViewModel,
    RefLookup,
    classify_installment_status,
    map_installment_to_row,
)


# --- classify_installment_status (pure, Requirement 8.4) ------------------


def test_status_paid_when_total_meets_amount() -> None:
    """Total paid >= amount means 'Pago' (mirrors core.is_paid)."""
    assert classify_installment_status(
        amount=10_000, total_paid=10_000, due_date=date(2026, 10, 10), today=date(2026, 10, 5)
    ) == "Pago"


def test_status_paid_when_total_exceeds_amount() -> None:
    """Overpayment still reads 'Pago'."""
    assert classify_installment_status(
        amount=10_000, total_paid=12_000, due_date=date(2026, 10, 10), today=date(2026, 10, 5)
    ) == "Pago"


def test_status_pendente_when_open_and_due_today_or_later() -> None:
    """Open and due_date >= today means 'Pendente'."""
    assert classify_installment_status(
        amount=10_000, total_paid=0, due_date=date(2026, 10, 10), today=date(2026, 10, 10)
    ) == "Pendente"
    assert classify_installment_status(
        amount=10_000, total_paid=5_000, due_date=date(2026, 11, 10), today=date(2026, 10, 10)
    ) == "Pendente"


def test_status_vencido_when_open_and_due_before_today() -> None:
    """Open and due_date < today means 'Vencido'."""
    assert classify_installment_status(
        amount=10_000, total_paid=0, due_date=date(2026, 9, 10), today=date(2026, 10, 10)
    ) == "Vencido"


# --- map_installment_to_row (pure, Requirement 8.3/8.6/8.7) ---------------


def _installment(number: int, amount: int, due: date) -> Installment:
    return Installment(expense_id=1, number=number, amount=amount, due_date=due)


def _expense(total_installments: int) -> Expense:
    return Expense(
        name="Airbnb Chalé",
        total_amount=60_000,
        ref_month=6,
        ref_year=2026,
        person_id=1,
        category_id=2,
        payment_method_id=3,
        total_installments=total_installments,
    )


def test_map_builds_row_with_plan_position_and_ptbr_amount() -> None:
    """The row carries 'n/total', the installment amount in R$ and due date."""
    installment = _installment(4, 10_000, date(2026, 10, 10))
    expense = _expense(6)

    row = map_installment_to_row(
        installment, expense, "Nubank", "Viagem", total_paid=0, today=date(2026, 10, 5)
    )

    assert row == InstallmentRow(
        name="Airbnb Chalé",
        installment_label="4/6",
        amount_display="R$ 100,00",
        due_date_display="10/10/2026",
        payment_method_label="Nubank",
        category_label="Viagem",
        status="Pendente",
    )


def test_map_classifies_status_from_total_paid_and_today() -> None:
    """The row status reflects the paid/overdue classification."""
    installment = _installment(2, 10_000, date(2026, 9, 10))

    row = map_installment_to_row(
        installment, _expense(6), "Pix", "Mercado", total_paid=0, today=date(2026, 10, 1)
    )

    assert row.status == "Vencido"


# --- InstallmentListViewModel.rows_for_period (integration, Req 8.1/8.5) --


def _build_ref_lookup(session: Session) -> RefLookup:
    """Build the id→name lookups from the reference repositories."""
    payment_methods = {
        method_id: name
        for method_id, name, _type in PaymentMethodRepository(session).list_all()
    }
    categories = {
        category_id: name
        for category_id, name, _requires in CategoryRepository(session).list_all()
    }
    return RefLookup(payment_methods=payment_methods, categories=categories)


def _seed_6x_purchase(session: Session) -> int:
    """Seed a 6-installment June purchase (due Jul–Dec 2026); return expense id.

    The installments are due one month apart starting in July, so the 4th
    installment falls in October — exactly the scenario the user described.
    """
    person_id = PersonRepository(session).add(name="Sueli")
    category_id = CategoryRepository(session).add(name="Viagem", requires_debtor=False)
    pm_id = PaymentMethodRepository(session).add(name="Nubank", type="card")
    expense = ExpenseRepository(session).add(
        Expense(
            name="Airbnb Chalé",
            total_amount=60_000,
            ref_month=6,
            ref_year=2026,
            person_id=person_id,
            category_id=category_id,
            payment_method_id=pm_id,
            total_installments=6,
        )
    )
    due_dates = [
        date(2026, 7, 10),
        date(2026, 8, 10),
        date(2026, 9, 10),
        date(2026, 10, 10),
        date(2026, 11, 10),
        date(2026, 12, 10),
    ]
    for number, due in enumerate(due_dates, start=1):
        InstallmentRepository(session).add(
            Installment(expense_id=expense.id, number=number, amount=10_000, due_date=due)
        )
    return expense.id


def test_rows_for_period_shows_the_installment_due_that_month(session: Session) -> None:
    """Querying October 2026 shows the 4th installment of the June purchase."""
    _seed_6x_purchase(session)
    session.flush()
    refs = _build_ref_lookup(session)

    rows = InstallmentListViewModel(session, refs).rows_for_period(2026, 10)

    assert len(rows) == 1
    assert rows[0].name == "Airbnb Chalé"
    assert rows[0].installment_label == "4/6"
    assert rows[0].due_date_display == "10/10/2026"


def test_rows_for_period_each_month_shows_its_own_installment(session: Session) -> None:
    """Each month shows exactly the installment due that month (one per month)."""
    _seed_6x_purchase(session)
    session.flush()
    refs = _build_ref_lookup(session)
    vm = InstallmentListViewModel(session, refs)

    for month, expected_number in [(7, 1), (8, 2), (9, 3), (10, 4), (11, 5), (12, 6)]:
        rows = vm.rows_for_period(2026, month)
        assert len(rows) == 1
        assert rows[0].installment_label == f"{expected_number}/6"


def test_rows_for_period_status_reflects_payments(session: Session) -> None:
    """A paid installment reads 'Pago'; an open future one reads 'Pendente'."""
    expense_id = _seed_6x_purchase(session)
    session.flush()
    # Pay the July installment (number 1) in full.
    july = InstallmentRepository(session).list_by_due_period(2026, 7)[0]
    PaymentRepository(session).add(
        Payment(installment_id=july.id, date=date(2026, 7, 5), amount=10_000)
    )
    session.flush()
    refs = _build_ref_lookup(session)

    vm = InstallmentListViewModel(session, refs)

    # today is fixed before the October due date so the open installment reads
    # 'Pendente' deterministically (independent of the real system date).
    assert vm.rows_for_period(2026, 7, today=date(2026, 7, 1))[0].status == "Pago"
    assert vm.rows_for_period(2026, 10, today=date(2026, 10, 5))[0].status == "Pendente"


def test_rows_for_period_empty_returns_empty_list(session: Session) -> None:
    """A period with no installments due returns [] (never None)."""
    refs = _build_ref_lookup(session)

    rows = InstallmentListViewModel(session, refs).rows_for_period(2026, 1)

    assert rows == []


def test_rows_for_period_lists_two_expenses_due_same_month(session: Session) -> None:
    """Two different expenses with installments due the same month both show."""
    person_id = PersonRepository(session).add(name="Sueli")
    category_id = CategoryRepository(session).add(name="Mercado", requires_debtor=False)
    pm_id = PaymentMethodRepository(session).add(name="Pix", type="pix")
    repo = ExpenseRepository(session)
    first = repo.add(
        Expense(
            name="Feira",
            total_amount=10_000,
            ref_month=9,
            ref_year=2026,
            person_id=person_id,
            category_id=category_id,
            payment_method_id=pm_id,
            total_installments=1,
        )
    )
    second = repo.add(
        Expense(
            name="Aluguel",
            total_amount=10_000,
            ref_month=9,
            ref_year=2026,
            person_id=person_id,
            category_id=category_id,
            payment_method_id=pm_id,
            total_installments=1,
        )
    )
    inst_repo = InstallmentRepository(session)
    inst_repo.add(
        Installment(expense_id=first.id, number=1, amount=10_000, due_date=date(2026, 10, 5))
    )
    inst_repo.add(
        Installment(expense_id=second.id, number=1, amount=10_000, due_date=date(2026, 10, 20))
    )
    session.flush()
    refs = _build_ref_lookup(session)

    rows = InstallmentListViewModel(session, refs).rows_for_period(2026, 10)

    assert {r.name for r in rows} == {"Feira", "Aluguel"}
    assert [r.due_date_display for r in rows] == ["05/10/2026", "20/10/2026"]
