"""Pure logic of the category dropdown: proration and the group/subgroup totals."""

import pytest

from core.domain import Expense, ExpenseItem

from ui.dto import GroupShare
from ui.viewmodels.category_breakdown import (
    NO_ITEMS_LABEL,
    breakdown_by_category,
    prorate_amounts,
)
from ui.viewmodels.category_spending import SpendEntry

GROUP_NAMES = {1: "Dieta", 2: "Besteira"}
SUBGROUP_NAMES = {10: "Carne", 11: "Carboidrato", 20: "Chocolate"}


def _expense(expense_id: int, category_id: int = 7) -> Expense:
    return Expense(
        name="Compra",
        total_amount=1,
        ref_month=12,
        ref_year=2026,
        person_id=1,
        category_id=category_id,
        payment_method_id=1,
        total_installments=1,
        id=expense_id,
    )


def _item(amount: int, group_id: int, subgroup_id: int) -> ExpenseItem:
    return ExpenseItem(
        product_id=1,
        quantity_base=1,
        unit_input="UN",
        amount=amount,
        group_id=group_id,
        subgroup_id=subgroup_id,
    )


def _sample_items() -> list[ExpenseItem]:
    return [_item(2_000, 1, 10), _item(1_000, 1, 11), _item(3_000, 2, 20)]


def _by_label(groups: tuple[GroupShare, ...]) -> dict[str, GroupShare]:
    return {group.label: group for group in groups}


def test_prorate_keeps_every_item_when_the_installment_is_the_whole_note() -> None:
    assert prorate_amounts([2_000, 1_000, 3_000], 6_000) == [2_000, 1_000, 3_000]


def test_prorate_scales_items_to_a_partial_installment() -> None:
    assert prorate_amounts([2_000, 1_000, 3_000], 3_000) == [1_000, 500, 1_500]


def test_prorate_always_sums_exactly_to_the_installment() -> None:
    shares = prorate_amounts([1, 1, 1], 2)

    assert sum(shares) == 2
    assert sorted(shares) == [0, 1, 1]


def test_prorate_rejects_items_that_sum_to_zero_naming_the_values() -> None:
    with pytest.raises(ValueError, match=r"\[0, 0\].*500"):
        prorate_amounts([0, 0], 500)


def test_groups_and_subgroups_are_totalled_largest_first() -> None:
    entries = [SpendEntry(_expense(1), 6_000)]

    result = breakdown_by_category(entries, {1: _sample_items()}, GROUP_NAMES, SUBGROUP_NAMES)

    groups = result[7]
    assert [(g.label, g.amount_cents) for g in groups] == [
        ("Besteira", 3_000),
        ("Dieta", 3_000),
    ]
    diet = _by_label(groups)["Dieta"]
    assert [(s.label, s.amount_cents) for s in diet.subgroups] == [
        ("Carne", 2_000),
        ("Carboidrato", 1_000),
    ]


def test_percentages_are_relative_to_the_category_total() -> None:
    entries = [SpendEntry(_expense(1), 6_000)]

    groups = breakdown_by_category(entries, {1: _sample_items()}, GROUP_NAMES, SUBGROUP_NAMES)[7]

    diet = _by_label(groups)["Dieta"]
    assert diet.amount_display == "R$ 30,00"
    assert diet.percent_display == "50,0%"
    assert diet.subgroups[0].percent_display == "33,3%"


def test_a_partial_installment_scales_the_items() -> None:
    entries = [SpendEntry(_expense(1), 3_000)]

    groups = breakdown_by_category(entries, {1: _sample_items()}, GROUP_NAMES, SUBGROUP_NAMES)[7]

    assert _by_label(groups)["Dieta"].amount_cents == 1_500
    assert sum(g.amount_cents for g in groups) == 3_000


def test_a_debtor_open_amount_scales_the_items() -> None:
    entries = [SpendEntry(_expense(1), 1_500)]  # half of the part is still open

    groups = breakdown_by_category(entries, {1: _sample_items()}, GROUP_NAMES, SUBGROUP_NAMES)[7]

    assert sum(g.amount_cents for g in groups) == 1_500


def test_spending_without_items_goes_to_the_last_row_without_subgroups() -> None:
    entries = [SpendEntry(_expense(1), 6_000), SpendEntry(_expense(2), 1_000)]

    groups = breakdown_by_category(entries, {1: _sample_items()}, GROUP_NAMES, SUBGROUP_NAMES)[7]

    assert groups[-1].label == NO_ITEMS_LABEL == "Sem itens detalhados"
    assert groups[-1].amount_cents == 1_000
    assert groups[-1].subgroups == ()
    assert sum(g.amount_cents for g in groups) == 7_000


def test_a_category_without_any_items_has_no_breakdown() -> None:
    entries = [SpendEntry(_expense(2, category_id=9), 1_000)]

    result = breakdown_by_category(entries, {}, GROUP_NAMES, SUBGROUP_NAMES)

    assert result == {}


def test_each_category_gets_its_own_breakdown() -> None:
    entries = [SpendEntry(_expense(1, 7), 6_000), SpendEntry(_expense(3, 8), 6_000)]
    items = {1: _sample_items(), 3: _sample_items()}

    result = breakdown_by_category(entries, items, GROUP_NAMES, SUBGROUP_NAMES)

    assert set(result) == {7, 8}


def test_an_unknown_group_id_falls_back_to_a_placeholder_label() -> None:
    entries = [SpendEntry(_expense(1), 500)]

    groups = breakdown_by_category(
        entries, {1: [_item(500, 99, 98)]}, GROUP_NAMES, SUBGROUP_NAMES
    )[7]

    assert groups[0].label == "Sem grupo"
    assert groups[0].subgroups[0].label == "Sem subgrupo"
