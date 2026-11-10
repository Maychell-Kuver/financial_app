"""ExpenseRepository.count_by_payment_method tests (TDD red phase, task 3.4).

The count backs the "delete card" guard: a card whose payment method still has
linked expenses must not be removed (Requirements 5.6, 5.3). Real migrated
SQLite via the `session` fixture from tests/db/conftest.py; no mocks.

Until `count_by_payment_method` exists these fail with AttributeError — the
expected red state.
"""

from sqlalchemy.orm import Session

from core.domain import Expense
from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    PaymentMethodRepository,
    PersonRepository,
)


def _add_expense(session: Session, payment_method_id: int, name: str = "Feira") -> None:
    """Persist one expense linked to `payment_method_id` with shared person/category."""
    person_id = _get_or_create_person(session)
    category_id = _get_or_create_category(session)
    ExpenseRepository(session).add(
        Expense(
            name=name,
            total_amount=10_000,
            ref_month=10,
            ref_year=2026,
            person_id=person_id,
            category_id=category_id,
            payment_method_id=payment_method_id,
            total_installments=1,
        )
    )


def _get_or_create_person(session: Session) -> int:
    repo = PersonRepository(session)
    existing = repo.list_with_ids()
    return existing[0][0] if existing else repo.add(name="Sueli")


def _get_or_create_category(session: Session) -> int:
    repo = CategoryRepository(session)
    existing = repo.list_all()
    return existing[0][0] if existing else repo.add(name="Mercado", requires_debtor=False)


def _add_method(session: Session, name: str) -> int:
    return PaymentMethodRepository(session).add(name=name, type="card")


def test_count_is_zero_when_payment_method_has_no_expenses(session: Session) -> None:
    pm_id = _add_method(session, "Nubank")

    assert ExpenseRepository(session).count_by_payment_method(pm_id) == 0


def test_count_is_one_with_a_single_linked_expense(session: Session) -> None:
    pm_id = _add_method(session, "Nubank")
    _add_expense(session, pm_id)

    assert ExpenseRepository(session).count_by_payment_method(pm_id) == 1


def test_count_returns_total_for_several_linked_expenses(session: Session) -> None:
    pm_id = _add_method(session, "Nubank")
    for index in range(3):
        _add_expense(session, pm_id, name=f"Gasto {index}")

    assert ExpenseRepository(session).count_by_payment_method(pm_id) == 3


def test_count_ignores_expenses_of_other_payment_methods(session: Session) -> None:
    target = _add_method(session, "Nubank")
    other = _add_method(session, "Itaú")
    _add_expense(session, target, name="Meu")
    _add_expense(session, other, name="Outro 1")
    _add_expense(session, other, name="Outro 2")

    repo = ExpenseRepository(session)

    assert repo.count_by_payment_method(target) == 1
    assert repo.count_by_payment_method(other) == 2
