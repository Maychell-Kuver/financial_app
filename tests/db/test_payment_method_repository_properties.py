"""PaymentMethodRepository property tests (card-management, TDD red phase).

Real migrated SQLite, no mocks. Until `InvalidRecordValueError` exists in
`db.repositories`, this module fails at import (ImportError) — the expected red
state.
"""

from db.repositories import InvalidRecordValueError

import pytest
from hypothesis import HealthCheck, given
from hypothesis import strategies as st

from tests.pbt import pbt_settings
from sqlalchemy.orm import Session

from db.models import PaymentMethod as PaymentMethodModel
from db.repositories import PaymentMethodRepository

OTHER_NAME = "Outro"
ORIGINAL_NAME = "Original"

# Characters that str.strip() never removes, so trim never changes the length.
_VISIBLE = st.characters(
    blacklist_categories=("Cs", "Z", "C"),
    blacklist_characters=" \t\n\r\x0b\x0c",
)

# Empty or whitespace-only names are invalid (the design's update_name trims).
_blank_names = st.text(alphabet=" \t\n\r", max_size=20)
# More than 100 visible characters: invalid regardless of trimming.
_too_long_names = st.text(alphabet=_VISIBLE, min_size=101, max_size=150)
_invalid_names = st.one_of(_blank_names, _too_long_names)
_valid_names = st.text(alphabet=_VISIBLE, min_size=1, max_size=100).filter(
    lambda name: name not in (OTHER_NAME, ORIGINAL_NAME)
)

_SETTINGS = pbt_settings(
    100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)


def _fresh_pair(session: Session) -> tuple[PaymentMethodRepository, int, int]:
    """Reset the table (per-example setup) and seed two payment methods."""
    session.rollback()
    session.query(PaymentMethodModel).delete()
    session.flush()
    repo = PaymentMethodRepository(session)
    target_id = repo.add(name=ORIGINAL_NAME, type="card")
    other_id = repo.add(name=OTHER_NAME, type="cash")
    return repo, target_id, other_id


# Feature: card-management, Property 14: Nome inválido no PaymentMethodRepository
@_SETTINGS
@given(bad_name=_invalid_names)
def test_invalid_name_raises_and_preserves_names(
    session: Session, bad_name: str
) -> None:
    """**Validates: Requirements 6.1, 6.3**"""
    repo, target_id, other_id = _fresh_pair(session)

    with pytest.raises(InvalidRecordValueError):
        repo.update_name(target_id, bad_name)

    assert set(repo.list_all()) == {
        (target_id, ORIGINAL_NAME, "card"),
        (other_id, OTHER_NAME, "cash"),
    }


# Feature: card-management, Property 14: Nome inválido no PaymentMethodRepository
@_SETTINGS
@given(good_name=_valid_names)
def test_valid_name_changes_only_that_record(
    session: Session, good_name: str
) -> None:
    """**Validates: Requirements 6.1, 6.3**"""
    repo, target_id, other_id = _fresh_pair(session)

    repo.update_name(target_id, good_name)

    assert set(repo.list_all()) == {
        (target_id, good_name, "card"),
        (other_id, OTHER_NAME, "cash"),
    }
