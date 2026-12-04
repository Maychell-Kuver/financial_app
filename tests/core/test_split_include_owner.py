"""split_expense with an optional owner part (rateio among debtors only).

``include_owner=True`` (the default) keeps the historical behaviour: index 0 is
the owner's part. ``include_owner=False`` returns only the debtor parts.
"""

import pytest

from core.services.expense_split import split_expense
from tests.conftest import make_expense


def test_default_still_includes_the_owner_part() -> None:
    result = split_expense(make_expense(), debtor_ids=[2, 3], total_amount=9_000)

    assert [e.debtor_id for e in result] == [None, 2, 3]
    assert [e.total_amount for e in result] == [3_000, 3_000, 3_000]


def test_without_owner_only_debtor_parts_are_returned() -> None:
    result = split_expense(
        make_expense(), debtor_ids=[2, 3], total_amount=9_000, include_owner=False
    )

    assert [e.debtor_id for e in result] == [2, 3]
    assert [e.total_amount for e in result] == [4_500, 4_500]


def test_without_owner_the_remainder_goes_to_the_first_debtor() -> None:
    result = split_expense(
        make_expense(), debtor_ids=[2, 3, 4], total_amount=10_000, include_owner=False
    )

    assert [e.total_amount for e in result] == [3_334, 3_333, 3_333]
    assert sum(e.total_amount for e in result) == 10_000


def test_without_owner_parts_share_one_group_id() -> None:
    result = split_expense(
        make_expense(), debtor_ids=[2, 3], total_amount=9_000, include_owner=False
    )

    assert result[0].group_id is not None
    assert {e.group_id for e in result} == {result[0].group_id}


def test_without_owner_parts_keep_the_owner_as_person() -> None:
    base = make_expense()

    result = split_expense(base, [2, 3], 9_000, include_owner=False)

    assert {e.person_id for e in result} == {base.person_id}


def test_without_owner_an_empty_debtor_list_names_the_value() -> None:
    with pytest.raises(ValueError, match=r"\[\]"):
        split_expense(make_expense(), [], 9_000, include_owner=False)
