"""CardRepository — persistence for the card table, speaking domain Cards."""

from sqlalchemy.orm import Session

from core.domain import Card

from db.models import Card as CardModel
from db.repositories.errors import InvalidRecordValueError, RecordNotFoundError
from db.repositories._mappers import card_to_model, model_to_card

# Single source of truth for the day range; the viewmodel validation imports these.
CARD_DAY_MIN: int = 1
CARD_DAY_MAX: int = 31


def _validate_day(field: str, value: int) -> None:
    """Raise InvalidRecordValueError unless value is an int in the day range."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidRecordValueError(field, value, _DAY_EXPECTED)
    if not CARD_DAY_MIN <= value <= CARD_DAY_MAX:
        raise InvalidRecordValueError(field, value, _DAY_EXPECTED)


_DAY_EXPECTED: str = f"integer between {CARD_DAY_MIN} and {CARD_DAY_MAX}"


class CardRepository:
    """CRUD for cards. Converts between core.domain.Card and the ORM model."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, card: Card) -> Card:
        """Insert a card and return a Card with its generated id populated."""
        model = card_to_model(card)
        self._session.add(model)
        self._session.flush()
        return model_to_card(model)

    def get(self, card_id: int) -> Card | None:
        """Return the domain Card for an id, or None if it does not exist."""
        model = self._session.get(CardModel, card_id)
        return model_to_card(model) if model is not None else None

    def list_all(self) -> list[tuple[int, str, int, int, int]]:
        """Return every card as (id, nickname, payment_method_id, due_day, closing_day).

        A compact tuple for UI dropdowns. closing_day is last so the credit
        schedule can pick the competence month without a second lookup. Empty
        table yields `[]`, never None.

        Example:
            >>> CardRepository(session).list_all()
            [(1, 'Nubank Roxinho', 1, 10, 3)]
        """
        return [
            (c.id, c.nickname, c.payment_method_id, c.due_day, c.closing_day)
            for c in self._session.query(CardModel).all()
        ]

    def update(self, card: Card) -> Card:
        """Update nickname, bank, closing_day and due_day of an existing card.

        Days are validated before touching the database. id and
        payment_method_id are never changed.

        Raises:
            InvalidRecordValueError: a day is outside CARD_DAY_MIN..CARD_DAY_MAX.
            RecordNotFoundError: card.id is None or does not exist.

        Example:
            >>> repo.update(Card(id=1, payment_method_id=1, nickname="Roxo",
            ...                  bank="Nubank", closing_day=5, due_day=15))
        """
        _validate_day("closing_day", card.closing_day)
        _validate_day("due_day", card.due_day)
        model = self._require_model(card.id)
        model.nickname = card.nickname
        model.bank = card.bank
        model.closing_day = card.closing_day
        model.due_day = card.due_day
        self._session.flush()
        return model_to_card(model)

    def delete(self, card_id: int) -> None:
        """Delete only the card row; the payment method is left to the caller.

        Raises:
            RecordNotFoundError: no card has this id.

        Example:
            >>> CardRepository(session).delete(1)
        """
        self._session.delete(self._require_model(card_id))
        self._session.flush()

    def list_all_full(self) -> list[Card]:
        """Return every card as a full domain Card, ordered by id.

        Example:
            >>> [c.nickname for c in CardRepository(session).list_all_full()]
            ['Nubank Roxinho']
        """
        models = self._session.query(CardModel).order_by(CardModel.id).all()
        return [model_to_card(m) for m in models]

    def _require_model(self, card_id: int | None) -> CardModel:
        """Fetch the ORM row or raise RecordNotFoundError (None id included)."""
        model = self._session.get(CardModel, card_id) if card_id is not None else None
        if model is None:
            raise RecordNotFoundError("card", card_id)
        return model

    def get_by_payment_method(self, payment_method_id: int) -> Card | None:
        """Return the domain Card for a payment_method id, or None.

        The expense form selects a payment method; the credit preview then
        needs the card's due_day. The payment_method_id ↔ card relation is 1:1
        (unique FK), so at most one row matches.
        """
        model = (
            self._session.query(CardModel)
            .filter(CardModel.payment_method_id == payment_method_id)
            .one_or_none()
        )
        return model_to_card(model) if model is not None else None
