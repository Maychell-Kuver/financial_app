"""CardRepository.list_all contract: rows carry closing_day as the last element.

Contract (credit-card-competence-month-fix, task 4.3, Req 1.4/2.4):
`list_all()` returns `(id, nickname, payment_method_id, due_day, closing_day)`.
Real migrated SQLite via the `session` fixture from tests/db/conftest.py.
"""

from sqlalchemy.orm import Session

from core.domain import Card
from db.repositories import CardRepository, PaymentMethodRepository


def _seed_card(session: Session, nickname: str, closing_day: int, due_day: int) -> Card:
    """Persist a card with its own payment method (payment_method_id is UNIQUE)."""
    pm_id = PaymentMethodRepository(session).add(name=nickname, type="card")
    card = Card(
        payment_method_id=pm_id,
        nickname=nickname,
        bank="Banco",
        closing_day=closing_day,
        due_day=due_day,
    )
    return CardRepository(session).add(card)


def test_list_all_returns_five_tuple_with_closing_day_last(session: Session) -> None:
    card = _seed_card(session, "Nubank Roxinho", closing_day=3, due_day=11)

    rows = CardRepository(session).list_all()

    assert rows == [(card.id, "Nubank Roxinho", card.payment_method_id, 11, 3)]


def test_list_all_closing_day_differs_from_due_day_per_card(session: Session) -> None:
    first = _seed_card(session, "Inter", closing_day=25, due_day=5)
    second = _seed_card(session, "Itau", closing_day=8, due_day=28)

    rows = CardRepository(session).list_all()

    assert set(rows) == {
        (first.id, "Inter", first.payment_method_id, 5, 25),
        (second.id, "Itau", second.payment_method_id, 28, 8),
    }


def test_list_all_every_row_has_five_int_or_str_fields(session: Session) -> None:
    _seed_card(session, "Nubank", closing_day=1, due_day=31)

    (row,) = CardRepository(session).list_all()

    assert len(row) == 5
    assert isinstance(row[4], int)


def test_list_all_empty_without_cards(session: Session) -> None:
    assert CardRepository(session).list_all() == []
