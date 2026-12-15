"""Pure helpers behind the items editor: build one item from the typed text."""

import pytest

from core.domain import ExpenseItem
from ui.viewmodels.expense_items import build_item, describe_item


def _build(**overrides: object) -> ExpenseItem:
    fields: dict = {
        "product_id": 7,
        "quantity_text": "0,5",
        "unit": "KG",
        "amount_text": "20,00",
        "group_id": 1,
        "subgroup_id": 2,
    }
    return build_item(**{**fields, **overrides})


def test_build_item_converts_quantity_to_the_base_unit_and_money_to_centavos() -> None:
    item = _build()

    assert (item.product_id, item.quantity_base, item.unit_input, item.amount) == (
        7, 500, "KG", 2_000,
    )
    assert (item.group_id, item.subgroup_id) == (1, 2)


def test_build_item_accepts_grams_and_the_currency_prefix() -> None:
    item = _build(quantity_text="500", unit="g", amount_text="R$ 1.234,56")

    assert (item.quantity_base, item.unit_input, item.amount) == (500, "G", 123_456)


@pytest.mark.parametrize(
    ("overrides", "needle"),
    [
        ({"quantity_text": "abc"}, "Quantidade inválida"),
        ({"quantity_text": "0"}, "Quantidade inválida"),
        ({"amount_text": "xx"}, "Valor monetário inválido"),
        ({"amount_text": "0,00"}, "Valor inválido"),
        ({"unit": "XX"}, "'XX'"),
    ],
)
def test_build_item_reports_what_is_wrong(
    overrides: dict[str, str], needle: str
) -> None:
    with pytest.raises(ValueError, match=needle):
        _build(**overrides)


def test_describe_item_gives_the_row_texts() -> None:
    item = _build()

    assert describe_item(item, "Guisado de acém", "Dieta", "Carne") == (
        "Guisado de acém", "0,5 KG", "R$ 20,00", "Dieta", "Carne",
    )
