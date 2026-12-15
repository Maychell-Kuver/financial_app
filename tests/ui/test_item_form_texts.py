"""item_form_texts: an item as the user would have typed it back into the form."""

import pytest

from core.domain import ExpenseItem

from ui.viewmodels.expense_items import item_form_texts


def _item(quantity_base: int, unit: str, amount: int) -> ExpenseItem:
    return ExpenseItem(
        product_id=1,
        quantity_base=quantity_base,
        unit_input=unit,
        amount=amount,
        group_id=1,
        subgroup_id=1,
    )


@pytest.mark.parametrize(
    ("quantity_base", "unit", "expected"),
    [
        (500, "KG", "0,5"),
        (5_000, "KG", "5"),
        (250, "G", "250"),
        (1_500, "L", "1,5"),
        (330, "ML", "330"),
        (6, "UN", "6"),
    ],
)
def test_the_quantity_is_shown_in_the_unit_it_was_typed(
    quantity_base: int, unit: str, expected: str
) -> None:
    assert item_form_texts(_item(quantity_base, unit, 100))[0] == expected


@pytest.mark.parametrize(
    ("amount", "expected"),
    [(2_000, "20,00"), (5, "0,05"), (123_450, "1.234,50")],
)
def test_the_amount_is_shown_without_the_currency_prefix(amount: int, expected: str) -> None:
    assert item_form_texts(_item(1, "UN", amount))[1] == expected


def test_the_texts_round_trip_through_build_item() -> None:
    from ui.viewmodels.expense_items import build_item

    original = _item(1_250, "KG", 3_075)
    quantity, amount = item_form_texts(original)

    rebuilt = build_item(
        product_id=1, quantity_text=quantity, unit="KG", amount_text=amount,
        group_id=1, subgroup_id=1,
    )

    assert (rebuilt.quantity_base, rebuilt.amount) == (1_250, 3_075)
