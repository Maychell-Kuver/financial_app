"""ExpenseRepository.list_by_group_id: the parts of one rateio."""

from sqlalchemy.orm import Session

from core.domain import Expense

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    PaymentMethodRepository,
    PersonRepository,
)


def _add_expense(session: Session, name: str, group_id: int | None) -> int:
    person_id = PersonRepository(session).add(name=f"Dono {name}")
    category_id = CategoryRepository(session).add(name=f"Cat {name}", requires_debtor=False)
    method_id = PaymentMethodRepository(session).add(name=f"Pix {name}", type="pix")
    saved = ExpenseRepository(session).add(
        Expense(
            name=name,
            total_amount=1_000,
            ref_month=12,
            ref_year=2026,
            person_id=person_id,
            category_id=category_id,
            payment_method_id=method_id,
            total_installments=1,
            group_id=group_id,
        )
    )
    return saved.id


def test_returns_only_the_expenses_of_the_group_ordered_by_id(session: Session) -> None:
    first = _add_expense(session, "a", 77)
    _add_expense(session, "b", 88)
    second = _add_expense(session, "c", 77)
    _add_expense(session, "d", None)

    found = ExpenseRepository(session).list_by_group_id(77)

    assert [e.id for e in found] == [first, second]


def test_unknown_group_returns_an_empty_list(session: Session) -> None:
    assert ExpenseRepository(session).list_by_group_id(12345) == []
