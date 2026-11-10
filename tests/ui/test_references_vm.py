"""Integration tests for ui.viewmodels.references.ReferenceDataViewModel.

The viewmodel loads the dropdown reference lists for the expense form from the
db repositories and maps each row to the matching ``ui.dto`` DTO. It receives a
Session (fixture ``session``) and must return plain DTOs with no Qt types.

Covers Requirement 3.3 (reference lists exposed as plain DTOs ready for the
view) and the isolation rules of Requirements 2.1/2.2 (no Qt, persistence only
through db.repositories). Data is seeded through the existing repositories so
the test exercises the real read helpers from Task 3.
"""

from sqlalchemy.orm import Session

from db.repositories import (
    CardRepository,
    CategoryRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from core.domain import Card

from ui.dto import CardRef, CategoryRef, PaymentMethodRef, PersonRef
from ui.viewmodels.references import ReferenceDataViewModel

# ---------------------------------------------------------------------------
# people()
# ---------------------------------------------------------------------------


def test_people_maps_seeded_rows_to_person_refs(session: Session) -> None:
    """people() returns a PersonRef per seeded person, with id and name."""
    alice_id = PersonRepository(session).add(name="Alice")
    bob_id = PersonRepository(session).add(name="Bob")

    people = ReferenceDataViewModel(session).people()

    assert people == [
        PersonRef(id=alice_id, name="Alice"),
        PersonRef(id=bob_id, name="Bob"),
    ]


def test_people_empty_table_returns_empty_list(session: Session) -> None:
    """people() returns [] (never None) when no person exists."""
    assert ReferenceDataViewModel(session).people() == []


# ---------------------------------------------------------------------------
# categories()
# ---------------------------------------------------------------------------


def test_categories_maps_seeded_rows_to_category_refs(session: Session) -> None:
    """categories() returns a CategoryRef carrying the requires_debtor flag."""
    repo = CategoryRepository(session)
    market_id = repo.add(name="Mercado", requires_debtor=False)
    loan_id = repo.add(name="Empréstimo", requires_debtor=True)

    categories = ReferenceDataViewModel(session).categories()

    assert categories == [
        CategoryRef(id=market_id, name="Mercado", requires_debtor=False),
        CategoryRef(id=loan_id, name="Empréstimo", requires_debtor=True),
    ]


def test_categories_empty_table_returns_empty_list(session: Session) -> None:
    """categories() returns [] when no category exists."""
    assert ReferenceDataViewModel(session).categories() == []


# ---------------------------------------------------------------------------
# payment_methods()
# ---------------------------------------------------------------------------


def test_payment_methods_maps_seeded_rows_to_refs(session: Session) -> None:
    """payment_methods() returns a PaymentMethodRef with id, name and type."""
    repo = PaymentMethodRepository(session)
    pix_id = repo.add(name="Pix", type="pix")
    card_id = repo.add(name="Nubank", type="card")

    methods = ReferenceDataViewModel(session).payment_methods()

    assert methods == [
        PaymentMethodRef(id=pix_id, name="Pix", type="pix"),
        PaymentMethodRef(id=card_id, name="Nubank", type="card"),
    ]


def test_payment_methods_empty_table_returns_empty_list(session: Session) -> None:
    """payment_methods() returns [] when no payment method exists."""
    assert ReferenceDataViewModel(session).payment_methods() == []


# ---------------------------------------------------------------------------
# cards()
# ---------------------------------------------------------------------------


def test_cards_maps_seeded_rows_to_card_refs(session: Session) -> None:
    """cards() returns a CardRef with id, nickname, payment_method_id, due_day."""
    pm_id = PaymentMethodRepository(session).add(name="Nubank", type="card")
    saved = CardRepository(session).add(
        Card(
            payment_method_id=pm_id,
            nickname="Nubank Roxinho",
            bank="Nubank",
            closing_day=3,
            due_day=10,
        )
    )

    cards = ReferenceDataViewModel(session).cards()

    assert cards == [
        CardRef(
            id=saved.id,
            nickname="Nubank Roxinho",
            payment_method_id=pm_id,
            due_day=10,
            closing_day=3,
        )
    ]


def test_cards_empty_table_returns_empty_list(session: Session) -> None:
    """cards() returns [] when no card exists."""
    assert ReferenceDataViewModel(session).cards() == []
