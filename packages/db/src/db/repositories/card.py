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
