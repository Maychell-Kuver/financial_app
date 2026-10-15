"""Unit tests for the equal-split and unequal-split services (tasks 6.2, 10.2).

Covers: split into 2 people, 3 people with remainder, group_id preservation,
debtor_id assignment order, custom unequal amounts, and validation errors.
"""

import pytest

from core.services.expense_split import split_expense, split_expense_unequal
from tests.conftest import make_expense


def test_split_two_people_equal() -> None:
    """50 000 ÷ 2 people → two equal parts of 25 000 each."""
    base = make_expense()
    result = split_expense(base, debtor_ids=[2], total_amount=50_000)

    assert len(result) == 2
    assert result[0].total_amount == 25_000
    assert result[0].debtor_id is None
    assert result[1].total_amount == 25_000
    assert result[1].debtor_id == 2


def test_split_three_people_remainder_goes_to_first() -> None:
    """50 000 ÷ 3 people → owner gets 16 668 (absorbs remainder=2), debtors get 16 666 each.

    50000 // 3 = 16666 base, remainder = 2 → owner gets 16666 + 2 = 16668.
    """
    base = make_expense()
    result = split_expense(base, debtor_ids=[2, 3], total_amount=50_000)

    assert result[0].total_amount == 16_668
    assert result[1].total_amount == 16_666
    assert result[2].total_amount == 16_666
    assert sum(e.total_amount for e in result) == 50_000


def test_split_preserves_group_id() -> None:
    """All returned expenses must share the same non-None group_id."""
    base = make_expense()
    result = split_expense(base, debtor_ids=[2], total_amount=50_000)

    assert result[0].group_id is not None
    assert result[0].group_id == result[1].group_id


def test_split_sets_debtor_id_correctly() -> None:
    """Index 0 is the owner (debtor_id=None); subsequent indices match debtor_ids in order."""
    base = make_expense()
    result = split_expense(base, debtor_ids=[5, 7], total_amount=30_000)

    assert result[0].debtor_id is None
    assert result[1].debtor_id == 5
    assert result[2].debtor_id == 7


# ---------------------------------------------------------------------------
# Unequal-split tests (task 10.2)
# ---------------------------------------------------------------------------


def test_unequal_split_custom_amounts() -> None:
    """Custom amounts [30 000, 20 000] are assigned correctly and sum to 50 000."""
    base = make_expense()  # total_amount=50_000 by default
    result = split_expense_unequal(base, parts=[(None, 30_000), (2, 20_000)])

    assert result[0].total_amount == 30_000
    assert result[0].debtor_id is None
    assert result[1].total_amount == 20_000
    assert result[1].debtor_id == 2
    assert sum(e.total_amount for e in result) == 50_000


def test_unequal_split_raises_if_sum_mismatch() -> None:
    """Parts summing to 45 000 ≠ 50 000 must raise ValueError with received/expected."""
    base = make_expense()
    with pytest.raises(ValueError, match="45000") as exc_info:
        split_expense_unequal(base, parts=[(None, 30_000), (2, 15_000)])
    # Also verify the expected total appears in the message.
    assert "50000" in str(exc_info.value)


def test_unequal_split_raises_if_parts_empty() -> None:
    """An empty parts list must raise ValueError."""
    base = make_expense()
    with pytest.raises(ValueError):
        split_expense_unequal(base, parts=[])


def test_unequal_split_raises_if_amount_nonpositive() -> None:
    """A part with amount=0 must raise ValueError (amounts must be > 0)."""
    base = make_expense()
    with pytest.raises(ValueError):
        split_expense_unequal(base, parts=[(None, 0)])


def test_split_single_person_no_debtor() -> None:
    """Equal split with debtor_ids=[] must raise ValueError (at least one debtor required)."""
    base = make_expense()
    with pytest.raises(ValueError):
        split_expense(base, debtor_ids=[], total_amount=50_000)


# ---------------------------------------------------------------------------
# Property-based tests (tasks 10.3, 10.4, 10.5)
# ---------------------------------------------------------------------------
# Feature: tdd-core-financialapp
from hypothesis import given, settings
from hypothesis import strategies as st


# Feature: tdd-core-financialapp, Property 6: equal split sum invariant
@settings(max_examples=200)
@given(
    total_amount=st.integers(min_value=1, max_value=999_999_999),
    n_debtors=st.integers(min_value=1, max_value=20),
)
def test_equal_split_sum_invariant(total_amount, n_debtors):
    """Property 6: sum of all parts equals total_amount for any valid equal split.

    Validates: Requirements 6.7
    """
    base = make_expense(total_amount=total_amount)
    debtor_ids = list(range(1, n_debtors + 1))
    result = split_expense(base, debtor_ids=debtor_ids, total_amount=total_amount)
    assert sum(e.total_amount for e in result) == total_amount


# Feature: tdd-core-financialapp, Property 7: equal split group invariant
@settings(max_examples=200)
@given(
    total_amount=st.integers(min_value=1, max_value=999_999_999),
    n_debtors=st.integers(min_value=1, max_value=20),
)
def test_equal_split_group_invariant(total_amount, n_debtors):
    """Property 7: every returned Expense shares the same non-None group_id.

    Validates: Requirements 6.8
    """
    base = make_expense(total_amount=total_amount)
    debtor_ids = list(range(1, n_debtors + 1))
    result = split_expense(base, debtor_ids=debtor_ids, total_amount=total_amount)
    group_ids = {e.group_id for e in result}
    assert len(group_ids) == 1
    assert None not in group_ids


# Feature: tdd-core-financialapp, Property 8: unequal split sum invariant
@settings(max_examples=200)
@given(
    raw_amounts=st.lists(
        st.integers(min_value=1, max_value=100_000),
        min_size=1, max_size=10
    ),
)
def test_unequal_split_sum_invariant(raw_amounts):
    """Property 8: sum of returned total_amount values equals base_expense.total_amount.

    Constructs parts from raw_amounts so they sum exactly to base_expense.total_amount.
    Validates: Requirements 7.8
    """
    total = sum(raw_amounts)
    base = make_expense(total_amount=total)
    # debtor_id: None for first part, 1, 2, ... for rest
    parts = [(None if i == 0 else i, amt) for i, amt in enumerate(raw_amounts)]
    result = split_expense_unequal(base, parts=parts)
    assert sum(e.total_amount for e in result) == total
