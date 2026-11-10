"""Shared test helpers for the card-management suite (test code only).

Reset, seed and snapshot helpers built on the existing repositories inside
``unit_of_work``, so the example and property tests share one setup path.
Only symbols that already exist in production are imported here, so this
module imports cleanly during the RED phase (Req 10.13).

Example:
    >>> reset_card_tables(session_factory)
    >>> card = seed_card(session_factory, "Roxinho")
    >>> seed_expense_for(session_factory, card.payment_method_id)
    >>> take_snapshot(session_factory).expense_count
    1
"""

from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Card, Expense

from db.models import Card as CardModel
from db.models import Expense as ExpenseModel
from db.models import Installment as InstallmentModel
from db.models import Payment as PaymentModel
from db.models import PaymentMethod as PaymentMethodModel
from db.repositories import (
    CardRepository,
    CategoryRepository,
    ExpenseRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.unit_of_work import unit_of_work

SessionFactory = sessionmaker[Session]

SUPPORT_PERSON_NAME = "Pessoa de apoio"
SUPPORT_CATEGORY_NAME = "Categoria de apoio"


@dataclass(frozen=True)
class DbSnapshot:
    """Observable state used to prove the database was (not) changed."""

    payment_methods: list[tuple[int, str, str]]
    cards: list[Card]
    expense_count: int


def reset_card_tables(session_factory: SessionFactory) -> None:
    """Empty expense, card and payment_method (setup, not an assertion).

    Hypothesis reuses function-scoped fixtures across examples, so each example
    starts here. Dependent installment/payment rows go first to satisfy FKs.
    """
    with unit_of_work(session_factory) as session:
        for model in (
            PaymentModel,
            InstallmentModel,
            ExpenseModel,
            CardModel,
            PaymentMethodModel,
        ):
            session.execute(delete(model))


def seed_card(
    session_factory: SessionFactory,
    nickname: str,
    bank: str = "Banco",
    closing_day: int = 3,
    due_day: int = 10,
) -> Card:
    """Insert a valid payment_method (type 'card') plus its card; return the Card."""
    with unit_of_work(session_factory) as session:
        method_id = PaymentMethodRepository(session).add(name=nickname, type="card")
        return CardRepository(session).add(
            Card(
                payment_method_id=method_id,
                nickname=nickname,
                bank=bank,
                closing_day=closing_day,
                due_day=due_day,
            )
        )


def ensure_support_refs(session_factory: SessionFactory) -> tuple[int, int]:
    """Return (person_id, category_id), creating the support rows only once."""
    with unit_of_work(session_factory) as session:
        people = dict((n, i) for i, n in PersonRepository(session).list_with_ids())
        person_id = people.get(SUPPORT_PERSON_NAME)
        if person_id is None:
            person_id = PersonRepository(session).add(name=SUPPORT_PERSON_NAME)
        categories = {n: i for i, n, _ in CategoryRepository(session).list_all()}
        category_id = categories.get(SUPPORT_CATEGORY_NAME)
        if category_id is None:
            category_id = CategoryRepository(session).add(
                name=SUPPORT_CATEGORY_NAME, requires_debtor=False
            )
    return person_id, category_id


def seed_expense_for(
    session_factory: SessionFactory, payment_method_id: int, name: str = "Compra"
) -> int:
    """Insert one expense linked to ``payment_method_id``; return its id."""
    person_id, category_id = ensure_support_refs(session_factory)
    with unit_of_work(session_factory) as session:
        saved = ExpenseRepository(session).add(
            Expense(
                name=name,
                total_amount=10_000,
                ref_month=1,
                ref_year=2026,
                person_id=person_id,
                category_id=category_id,
                payment_method_id=payment_method_id,
                total_installments=1,
            )
        )
        return saved.id


def take_snapshot(session_factory: SessionFactory) -> DbSnapshot:
    """Capture payment_method rows, full card rows and the expense count."""
    with unit_of_work(session_factory) as session:
        methods = sorted(PaymentMethodRepository(session).list_all())
        card_repo = CardRepository(session)
        card_ids = sorted(row[0] for row in card_repo.list_all())
        cards = [card_repo.get(card_id) for card_id in card_ids]
        count = session.execute(select(func.count()).select_from(ExpenseModel))
        return DbSnapshot(methods, cards, count.scalar_one())
