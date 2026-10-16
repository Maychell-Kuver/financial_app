"""CardRepository — persistence for the card table, speaking domain Cards."""

from sqlalchemy.orm import Session

from core.domain import Card

from db.models import Card as CardModel
from db.repositories._mappers import card_to_model, model_to_card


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

    def list_all(self) -> list[tuple[int, str, int, int]]:
        """Return every card as (id, nickname, payment_method_id, due_day).

        A compact tuple for UI dropdowns — the full domain Card is fetched via
        `get_by_payment_method` only when the preview needs the due_day. Empty
        table yields `[]`, never None.

        Example:
            >>> CardRepository(session).list_all()
            [(1, 'Nubank Roxinho', 1, 10)]
        """
        return [
            (c.id, c.nickname, c.payment_method_id, c.due_day)
            for c in self._session.query(CardModel).all()
        ]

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
