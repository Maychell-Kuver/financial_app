"""Property tests for CardRepository (TDD red phase).

The `session` fixture is function-scoped and Hypothesis reuses it across
examples, so each example rolls back in `finally` (repositories only flush)
to start from a clean database.
"""

from db.repositories import CARD_DAY_MIN, CARD_DAY_MAX

from hypothesis import HealthCheck, given, strategies as st

from tests.pbt import pbt_settings
from sqlalchemy.orm import Session

from core.domain import Card
from db.repositories import CardRepository, PaymentMethodRepository
from db.repositories import InvalidRecordValueError

import pytest

_text = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
    min_size=1,
    max_size=50,
).filter(lambda value: value.strip() != "")
_day = st.integers(min_value=CARD_DAY_MIN, max_value=CARD_DAY_MAX)
# Boundaries 0 and 32 are listed explicitly so they are always exercised.
_invalid_day = st.one_of(
    st.sampled_from([CARD_DAY_MIN - 1, CARD_DAY_MAX + 1]),
    st.integers(max_value=CARD_DAY_MIN - 1),
    st.integers(min_value=CARD_DAY_MAX + 1),
)


# Feature: card-management, Property 1: Round-trip do CardRepository
# Validates: Requirements 3.5, 6.12
@pbt_settings(
    100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(nickname=_text, bank=_text, closing_day=_day, due_day=_day)
def test_card_repository_round_trip(
    session: Session, nickname: str, bank: str, closing_day: int, due_day: int
) -> None:
    try:
        pm_id = PaymentMethodRepository(session).add(name=nickname, type="card")
        repo = CardRepository(session)

        saved = repo.add(
            Card(
                payment_method_id=pm_id,
                nickname=nickname,
                bank=bank,
                closing_day=closing_day,
                due_day=due_day,
            )
        )
        loaded = repo.get(saved.id)

        assert loaded is not None
        assert (
            loaded.nickname,
            loaded.bank,
            loaded.closing_day,
            loaded.due_day,
            loaded.payment_method_id,
        ) == (nickname, bank, closing_day, due_day, pm_id)
    finally:
        session.rollback()


# Feature: card-management, Property 4: Repositório rejeita dia fora do intervalo
# Validates: Requirements 6.8
@pbt_settings(
    100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(
    invalid_day=_invalid_day,
    field=st.sampled_from(["closing_day", "due_day"]),
    closing_day=_day,
    due_day=_day,
)
def test_card_repository_update_rejects_day_out_of_range(
    session: Session, invalid_day: int, field: str, closing_day: int, due_day: int
) -> None:
    try:
        pm_id = PaymentMethodRepository(session).add(name="Roxo", type="card")
        repo = CardRepository(session)
        saved = repo.add(
            Card(
                payment_method_id=pm_id,
                nickname="Roxo",
                bank="Nubank",
                closing_day=closing_day,
                due_day=due_day,
            )
        )
        changes = {"closing_day": closing_day, "due_day": due_day, field: invalid_day}

        with pytest.raises(InvalidRecordValueError):
            repo.update(
                Card(
                    id=saved.id,
                    payment_method_id=pm_id,
                    nickname="Roxo",
                    bank="Nubank",
                    **changes,
                )
            )

        loaded = repo.get(saved.id)
        assert loaded is not None
        assert (loaded.closing_day, loaded.due_day) == (closing_day, due_day)
    finally:
        session.rollback()
