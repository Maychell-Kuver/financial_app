"""ExpenseItem domain entity, the note total and the rateio distribution."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from core.domain import ExpenseItem
from core.services.expense_items import distribute_items, sum_items


def make_item(**kwargs: object) -> ExpenseItem:
    """An ExpenseItem with sensible defaults, overrideable via kwargs."""
    defaults: dict = {
        "product_id": 1,
        "quantity_base": 500,
        "unit_input": "KG",
        "amount": 2_000,
        "group_id": 1,
        "subgroup_id": 1,
    }
    return ExpenseItem(**{**defaults, **kwargs})


def test_expense_item_ids_default_to_none() -> None:
    item = make_item()

    assert item.id is None
    assert item.expense_id is None


def test_sum_items_adds_the_amount_of_every_item() -> None:
    items = [make_item(amount=2_000), make_item(amount=1_000), make_item(amount=3_000)]

    assert sum_items(items) == 6_000


def test_sum_items_of_nothing_is_zero() -> None:
    assert sum_items([]) == 0


def test_distribute_gives_each_part_exactly_its_total() -> None:
    items = [make_item(amount=2_000, quantity_base=500), make_item(amount=1_000, quantity_base=6)]

    parts = distribute_items(items, [1_500, 1_500])

    assert [sum_items(part) for part in parts] == [1_500, 1_500]


def test_distribute_keeps_the_total_quantity_of_every_item() -> None:
    items = [make_item(amount=2_001, quantity_base=7), make_item(amount=999, quantity_base=500)]

    parts = distribute_items(items, [1_500, 1_500])

    # Both items share product_id=1 in this fixture, so the pieces add up per product.
    pieces = [piece for part in parts for piece in part]
    assert sum(piece.quantity_base for piece in pieces) == 7 + 500


def test_distribute_keeps_group_subgroup_unit_and_product() -> None:
    item = make_item(product_id=9, group_id=3, subgroup_id=4, unit_input="L")

    parts = distribute_items([item], [item.amount // 2, item.amount - item.amount // 2])

    for piece in parts[0]:
        assert (piece.product_id, piece.group_id, piece.subgroup_id, piece.unit_input) == (
            9, 3, 4, "L",
        )


def test_distribute_rejects_part_totals_that_do_not_add_up() -> None:
    with pytest.raises(ValueError, match="3000"):
        distribute_items([make_item(amount=3_000)], [1_000, 1_000])


def test_distribute_a_single_part_returns_the_items_unchanged() -> None:
    items = [make_item(amount=2_000), make_item(amount=1_000)]

    parts = distribute_items(items, [3_000])

    assert [(i.amount, i.quantity_base) for i in parts[0]] == [
        (2_000, 500),
        (1_000, 500),
    ]


@settings(max_examples=100)
@given(
    amounts=st.lists(st.integers(min_value=1, max_value=100_000), min_size=1, max_size=6),
    quantities=st.lists(st.integers(min_value=1, max_value=50_000), min_size=6, max_size=6),
    weights=st.lists(st.integers(min_value=1, max_value=10), min_size=2, max_size=4),
)
def test_distribution_preserves_part_totals_and_item_totals(
    amounts: list[int], quantities: list[int], weights: list[int]
) -> None:
    items = [
        make_item(product_id=i + 1, amount=a, quantity_base=quantities[i])
        for i, a in enumerate(amounts)
    ]
    total = sum(amounts)
    part_totals = [total * w // sum(weights) for w in weights]
    part_totals[0] += total - sum(part_totals)

    parts = distribute_items(items, part_totals)

    assert [sum_items(part) for part in parts] == part_totals
    for item in items:
        pieces = [p for part in parts for p in part if p.product_id == item.product_id]
        assert sum(p.amount for p in pieces) == item.amount
        assert sum(p.quantity_base for p in pieces) == item.quantity_base
        assert all(p.amount >= 0 and p.quantity_base >= 0 for p in pieces)
