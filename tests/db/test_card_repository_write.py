"""CardRepository write-side tests: update, delete, list_all_full (TDD red phase).

Real migrated SQLite via the `session` fixture from tests/db/conftest.py; no mocks.
Until the production code exists these fail at import (CARD_DAY_MIN & co).
"""

from db.repositories import CARD_DAY_MIN, CARD_DAY_MAX, RecordNotFoundError, InvalidRecordValueError

import pytest
from sqlalchemy.orm import Session

from core.domain import Card
from db.repositories import CardRepository, PaymentMethodRepository


# --- seed helpers ---------------------------------------------------------


def _seed_card(session: Session, nickname: str = "Nubank", **overrides: int | str) -> Card:
    """Persist a card with its own payment method (card.payment_method_id is UNIQUE)."""
    pm_id = PaymentMethodRepository(session).add(name=nickname, type="card")
    values: dict[str, int | str] = dict(
        payment_method_id=pm_id,
        nickname=nickname,
        bank="Nubank",
        closing_day=3,
        due_day=10,
    )
    values.update(overrides)
    return CardRepository(session).add(Card(**values))


# --- constants ------------------------------------------------------------


def test_day_bounds_are_1_and_31() -> None:
    assert (CARD_DAY_MIN, CARD_DAY_MAX) == (1, 31)


# --- update ---------------------------------------------------------------


def test_update_changes_the_four_editable_fields(session: Session) -> None:
    saved = _seed_card(session)
    repo = CardRepository(session)

    repo.update(
        Card(
            id=saved.id,
            payment_method_id=saved.payment_method_id,
            nickname="Roxo",
            bank="Itaú",
            closing_day=5,
            due_day=15,
        )
    )

    loaded = repo.get(saved.id)
    assert loaded is not None
    assert (loaded.nickname, loaded.bank, loaded.closing_day, loaded.due_day) == (
        "Roxo",
        "Itaú",
        5,
        15,
    )


def test_update_keeps_id_and_payment_method_id(session: Session) -> None:
    saved = _seed_card(session)
    repo = CardRepository(session)

    repo.update(
        Card(
            id=saved.id,
            payment_method_id=saved.payment_method_id,
            nickname="Outro",
            bank="Banco",
            closing_day=1,
            due_day=2,
        )
    )

    loaded = repo.get(saved.id)
    assert loaded is not None
    assert loaded.id == saved.id
    assert loaded.payment_method_id == saved.payment_method_id


def test_update_leaves_other_cards_untouched(session: Session) -> None:
    target = _seed_card(session, nickname="Alvo")
    other = _seed_card(session, nickname="Outro", bank="Inter", closing_day=7, due_day=20)
    repo = CardRepository(session)

    repo.update(
        Card(
            id=target.id,
            payment_method_id=target.payment_method_id,
            nickname="Alvo 2",
            bank="X",
            closing_day=9,
            due_day=19,
        )
    )

    assert repo.get(other.id) == other


def test_update_missing_id_raises_record_not_found(session: Session) -> None:
    saved = _seed_card(session)
    repo = CardRepository(session)

    with pytest.raises(RecordNotFoundError, match="999"):
        repo.update(
            Card(
                id=999,
                payment_method_id=saved.payment_method_id,
                nickname="X",
                bank="Y",
                closing_day=1,
                due_day=1,
            )
        )

    assert repo.get(saved.id) == saved


@pytest.mark.parametrize("bad_day", [0, 32])
@pytest.mark.parametrize("field", ["closing_day", "due_day"])
def test_update_day_out_of_range_raises_and_preserves(
    session: Session, field: str, bad_day: int
) -> None:
    saved = _seed_card(session)
    repo = CardRepository(session)
    values: dict[str, int | str] = dict(
        id=saved.id,
        payment_method_id=saved.payment_method_id,
        nickname="Novo",
        bank="Novo",
        closing_day=4,
        due_day=14,
    )
    values[field] = bad_day

    with pytest.raises(InvalidRecordValueError, match=str(bad_day)):
        repo.update(Card(**values))

    assert repo.get(saved.id) == saved


@pytest.mark.parametrize("good_day", [CARD_DAY_MIN, CARD_DAY_MAX])
def test_update_accepts_boundary_days(session: Session, good_day: int) -> None:
    saved = _seed_card(session)
    repo = CardRepository(session)

    repo.update(
        Card(
            id=saved.id,
            payment_method_id=saved.payment_method_id,
            nickname=saved.nickname,
            bank=saved.bank,
            closing_day=good_day,
            due_day=good_day,
        )
    )

    loaded = repo.get(saved.id)
    assert loaded is not None
    assert (loaded.closing_day, loaded.due_day) == (good_day, good_day)


# --- delete ---------------------------------------------------------------


def test_delete_removes_only_the_card_row(session: Session) -> None:
    target = _seed_card(session, nickname="Alvo")
    other = _seed_card(session, nickname="Fica")
    repo = CardRepository(session)

    repo.delete(target.id)

    assert repo.get(target.id) is None
    assert repo.get(other.id) == other
    # The payment method is the caller's responsibility: it must survive.
    method_ids = {row[0] for row in PaymentMethodRepository(session).list_all()}
    assert target.payment_method_id in method_ids


def test_delete_missing_id_raises_record_not_found(session: Session) -> None:
    saved = _seed_card(session)
    repo = CardRepository(session)

    with pytest.raises(RecordNotFoundError, match="999"):
        repo.delete(999)

    assert repo.get(saved.id) == saved


# --- list_all_full --------------------------------------------------------


def test_list_all_full_returns_domain_cards_with_all_fields(session: Session) -> None:
    first = _seed_card(session, nickname="Nubank", bank="Nubank", closing_day=3, due_day=10)
    second = _seed_card(session, nickname="Inter", bank="Inter", closing_day=8, due_day=28)

    cards = CardRepository(session).list_all_full()

    assert all(isinstance(card, Card) for card in cards)
    assert sorted(cards, key=lambda card: card.id) == [first, second]


def test_list_all_full_empty_without_cards(session: Session) -> None:
    assert CardRepository(session).list_all_full() == []
