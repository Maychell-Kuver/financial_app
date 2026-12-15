"""Seed helpers for the creditor (dívida com pessoa) tests (setup only).

Stable API:
    seed_creditor(session_factory, name, payment_info) -> person id
    person_debt_method_id(session_factory) -> payment method id
    seed_debt(session_factory, ...) -> list[int]  # installment ids, in order
    payments_of(session_factory, installment_id) -> list[Payment]

``seed_debt`` writes the expense and its installments directly through the
repositories, so the report and payment tests do not depend on the form.
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Expense, Installment, Payment, Person
from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PaymentRepository,
    PersonRepository,
)
from ui.unit_of_work import unit_of_work

SessionFactory = sessionmaker[Session]
OWNER_NAME = "Dono da dívida"
CATEGORY_NAME = "Mobilidade"


def _find_person(session: Session, name: str) -> int | None:
    return next((p.id for p in PersonRepository(session).list_people() if p.name == name), None)


def seed_creditor(
    session_factory: SessionFactory, name: str = "Matheus", payment_info: str = "Pix: 123"
) -> int:
    """Find or create an active creditor-only person; return its id."""
    with unit_of_work(session_factory) as session:
        found = _find_person(session, name)
        if found is not None:
            return found
        return PersonRepository(session).add_person(
            Person(
                id=None, name=name, can_own=False, can_be_debtor=False,
                gross_salary=0, salary_deductions=0, is_tither=False,
                is_offerer=False, offering_percent=0, active=True,
                can_be_creditor=True, payment_info=payment_info,
            )
        )


def person_debt_method_id(session_factory: SessionFactory) -> int:
    """Id of the 'person_debt' payment method (the bootstrap ensures it in the app)."""
    with unit_of_work(session_factory) as session:
        return PaymentMethodRepository(session).ensure_person_debt_method()


def _owner_and_category(session: Session) -> tuple[int, int]:
    people = PersonRepository(session)
    owner = _find_person(session, OWNER_NAME)
    if owner is None:
        owner = people.add(name=OWNER_NAME)
    categories = {n: i for i, n, _ in CategoryRepository(session).list_all()}
    category = categories.get(CATEGORY_NAME)
    if category is None:
        category = CategoryRepository(session).add(name=CATEGORY_NAME, requires_debtor=False)
    return owner, category


def seed_debt(
    session_factory: SessionFactory,
    *,
    creditor: str = "Matheus",
    payment_info: str = "Pix: 123",
    name: str = "Moto",
    months: tuple[int, ...] = (1, 2, 3),
    amount: int = 30_000,
    year: int = 2037,
    paid_numbers: tuple[int, ...] = (),
) -> list[int]:
    """Seed one debt: one installment per month (due day 11), some already paid."""
    creditor_id = seed_creditor(session_factory, creditor, payment_info)
    method_id = person_debt_method_id(session_factory)
    with unit_of_work(session_factory) as session:
        owner, category = _owner_and_category(session)
        expense = ExpenseRepository(session).add(
            Expense(
                name=name, total_amount=amount * len(months), ref_month=months[0],
                ref_year=year, person_id=owner, category_id=category,
                payment_method_id=method_id, total_installments=len(months),
                creditor_id=creditor_id,
            )
        )
        ids: list[int] = []
        for number, month in enumerate(months, start=1):
            saved = InstallmentRepository(session).add(
                Installment(
                    expense_id=expense.id, number=number, amount=amount,
                    due_date=date(year, month, 11),
                    reference_month=month, reference_year=year,
                )
            )
            ids.append(saved.id)
            if number in paid_numbers:
                PaymentRepository(session).add(
                    Payment(installment_id=saved.id, date=date(year, month, 11), amount=amount)
                )
    return ids


def payments_of(session_factory: SessionFactory, installment_id: int) -> list[Payment]:
    with unit_of_work(session_factory) as session:
        return PaymentRepository(session).list_by_installment(installment_id)
