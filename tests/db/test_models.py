"""ORM model persistence tests.

Exercises each model against a migrated database: round-trip persistence,
server-side defaults, and the card ↔ payment_method 1:1 uniqueness.
"""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db.models import Card, Category, Expense, Installment, Payment, PaymentMethod, Person


def _make_card_payment_method(session: Session) -> PaymentMethod:
    """Persist and return a 'card'-typed payment method for reuse."""
    pm = PaymentMethod(name="Nubank", type="card")
    session.add(pm)
    session.flush()
    return pm


def test_person_round_trip(session: Session) -> None:
    session.add(Person(name="Sueli"))
    session.commit()
    loaded = session.query(Person).filter_by(name="Sueli").one()
    assert loaded.id is not None
    assert loaded.name == "Sueli"


def test_category_requires_debtor_defaults_to_zero(session: Session) -> None:
    session.add(Category(name="Mercado"))
    session.commit()
    loaded = session.query(Category).filter_by(name="Mercado").one()
    assert loaded.requires_debtor == 0


def test_expense_total_installments_defaults_to_one(session: Session) -> None:
    session.add(Person(name="Sueli"))
    session.add(Category(name="Mercado"))
    session.add(PaymentMethod(name="Dinheiro", type="cash"))
    session.flush()
    session.add(
        Expense(
            name="Feira",
            total_amount=4250,
            ref_month=10,
            ref_year=2026,
            person_id=1,
            category_id=1,
            payment_method_id=1,
        )
    )
    session.commit()
    loaded = session.query(Expense).filter_by(name="Feira").one()
    assert loaded.total_installments == 1


def test_card_is_one_to_one_with_payment_method(session: Session) -> None:
    pm = _make_card_payment_method(session)
    session.add(
        Card(
            payment_method_id=pm.id,
            nickname="Nubank",
            bank="Nubank",
            closing_day=3,
            due_day=10,
        )
    )
    session.commit()

    # Second card on the same payment_method violates the UNIQUE FK.
    session.add(
        Card(
            payment_method_id=pm.id,
            nickname="Dup",
            bank="Nubank",
            closing_day=3,
            due_day=10,
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()


def test_installment_and_payment_round_trip(session: Session) -> None:
    session.add(Person(name="Sueli"))
    session.add(Category(name="Mercado"))
    session.add(PaymentMethod(name="Dinheiro", type="cash"))
    session.flush()
    expense = Expense(
        name="Feira",
        total_amount=10000,
        ref_month=10,
        ref_year=2026,
        person_id=1,
        category_id=1,
        payment_method_id=1,
    )
    session.add(expense)
    session.flush()
    installment = Installment(
        expense_id=expense.id, number=1, amount=10000, due_date="2026-10-10"
    )
    session.add(installment)
    session.flush()
    session.add(
        Payment(installment_id=installment.id, date="2026-10-05", amount=4000)
    )
    session.commit()

    loaded = session.query(Payment).one()
    assert loaded.amount == 4000
    assert loaded.installment_id == installment.id
