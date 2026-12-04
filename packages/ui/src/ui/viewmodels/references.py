"""ReferenceDataViewModel — reference lists for the expense-form dropdowns.

Loads people, categories, payment methods and cards through the db
repositories and maps each row to the matching ``ui.dto`` DTO, so the view
receives plain data with no SQLAlchemy or Qt types.

Serves Requirement 3.3 (reference lists exposed as plain DTOs ready for the
view) while honouring Requirements 2.1/2.2 (no Qt imports; persistence only
through db.repositories).
"""

from sqlalchemy.orm import Session

from core.domain import PersonType

from db.repositories import (
    CardRepository,
    CategoryRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.dto import CardRef, CategoryRef, PaymentMethodRef, PersonRef


class ReferenceDataViewModel:
    """Expose the dropdown reference lists as read-only DTOs.

    Takes a Session (the read path needs no transaction of its own) and reads
    through the db repositories' additive list helpers. Every list is empty,
    never None, when its table has no rows.

    Example:
        >>> ReferenceDataViewModel(session).people()
        [PersonRef(id=1, name='Alice')]
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def people(self) -> list[PersonRef]:
        """Return every person as a PersonRef for the person dropdown."""
        rows = PersonRepository(self._session).list_with_ids()
        return [PersonRef(id=person_id, name=name) for person_id, name in rows]

    def owners(self) -> list[PersonRef]:
        """Return active members only, for the expense owner combo (Req 7.1, 7.3)."""
        return self._active_refs(PersonType.MEMBER)

    def debtors(self) -> list[PersonRef]:
        """Return active debtors only, for the debtor combo (Req 7.2, 7.3)."""
        return self._active_refs(PersonType.DEBTOR)

    def all_people_lookup(self) -> dict[int, str]:
        """Map every person id (any type, active or not) to its full name (Req 7.4).

        Example:
            >>> vm.all_people_lookup()
            {1: 'Alice'}
        """
        people = PersonRepository(self._session).list_people()
        return {p.id: p.name for p in people if p.id is not None}

    def _active_refs(self, person_type: PersonType) -> list[PersonRef]:
        """Return active people of one type as PersonRef DTOs."""
        people = PersonRepository(self._session).list_active_by_type(person_type)
        return [
            PersonRef(
                id=p.id, name=p.name, is_tither=p.is_tither, is_offerer=p.is_offerer
            )
            for p in people
            if p.id is not None
        ]

    def categories(self) -> list[CategoryRef]:
        """Return every category as a CategoryRef carrying requires_debtor."""
        rows = CategoryRepository(self._session).list_all()
        return [
            CategoryRef(id=category_id, name=name, requires_debtor=requires_debtor)
            for category_id, name, requires_debtor in rows
        ]

    def payment_methods(self) -> list[PaymentMethodRef]:
        """Return every payment method as a PaymentMethodRef with its type."""
        rows = PaymentMethodRepository(self._session).list_all()
        return [
            PaymentMethodRef(id=method_id, name=name, type=method_type)
            for method_id, name, method_type in rows
        ]

    def cards(self) -> list[CardRef]:
        """Return every card as a CardRef with its due and closing days."""
        rows = CardRepository(self._session).list_all()
        return [
            CardRef(
                id=card_id,
                nickname=nickname,
                payment_method_id=payment_method_id,
                due_day=due_day,
                closing_day=closing_day,
            )
            for card_id, nickname, payment_method_id, due_day, closing_day in rows
        ]
