"""Saving a detailed purchase: the total is the sum of the items (single path).

The simple mode keeps working exactly as before and never stores items.
"""

from dataclasses import replace

import pytest
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import ExpenseRepository
from tests.ui.item_support import (
    count_all_items,
    detailed_draft,
    items_of,
    sample_items,
    save_ok,
    seed_catalog,
)
from tests.ui.rateio_support import (
    expenses_of,
    installments_of,
    rateio_draft,
    seed_rateio_refs,
)
from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel

SessionFactory = sessionmaker[Session]


@pytest.fixture
def setup(session_factory: SessionFactory) -> tuple[dict[str, int], dict[str, int]]:
    """(refs, catalog) seeded in the test database."""
    return seed_rateio_refs(session_factory), seed_catalog(session_factory)


def test_draft_defaults_are_simple_mode(
    setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, _ = setup

    draft = rateio_draft(refs, debtors=[])

    assert draft.detailed is False and draft.items == []


def test_a_detailed_purchase_is_saved_with_its_items_and_the_summed_total(
    session_factory: SessionFactory, setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, catalog = setup

    expense_id = save_ok(session_factory, detailed_draft(refs, sample_items(catalog)))

    with unit_of_work(session_factory) as session:
        expense = ExpenseRepository(session).get(expense_id)
    stored = items_of(session_factory, expense_id)
    assert expense.total_amount == 6_000
    assert [(i.quantity_base, i.unit_input, i.amount) for i in stored] == [
        (500, "KG", 2_000),
        (5_000, "KG", 1_000),
        (6, "UN", 3_000),
    ]
    assert [i.subgroup_id for i in stored] == [
        catalog["meat_sub"], catalog["carb_sub"], catalog["choc_sub"],
    ]
    assert [i.amount for i in installments_of(session_factory, expense_id)] == [6_000]


def test_the_simple_mode_stores_no_items_even_if_items_are_present(
    session_factory: SessionFactory, setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, catalog = setup
    draft = detailed_draft(refs, sample_items(catalog), detailed=False)

    expense_id = save_ok(session_factory, draft)

    assert items_of(session_factory, expense_id) == []


def test_a_detailed_purchase_in_installments_stores_the_items_once(
    session_factory: SessionFactory, setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, catalog = setup
    draft = detailed_draft(
        refs, sample_items(catalog), method="boleto", total_installments=3
    )

    expense_id = save_ok(session_factory, draft)

    assert [i.amount for i in installments_of(session_factory, expense_id)] == [
        2_000, 2_000, 2_000,
    ]
    assert len(items_of(session_factory, expense_id)) == 3
    assert count_all_items(session_factory) == 3


def _errors(draft: ExpenseDraft) -> list[str]:
    return ExpenseFormViewModel().validate(draft)


def test_a_detailed_draft_needs_at_least_one_item(
    setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, _ = setup
    draft = detailed_draft(refs, [], total_amount=100)

    assert any("item" in error.lower() for error in _errors(draft))


def test_a_detailed_total_must_equal_the_sum_of_the_items(
    setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, catalog = setup
    draft = detailed_draft(refs, sample_items(catalog), total_amount=5_999)

    errors = _errors(draft)

    assert any("5999" in error and "6000" in error for error in errors)


@pytest.mark.parametrize(
    ("field", "value", "needle"),
    [("amount", 0, "0"), ("quantity_base", 0, "0")],
)
def test_an_item_with_zero_amount_or_quantity_is_invalid(
    setup: tuple[dict[str, int], dict[str, int]], field: str, value: int, needle: str
) -> None:
    refs, catalog = setup
    items = sample_items(catalog)
    items[1] = replace(items[1], **{field: value})
    draft = detailed_draft(refs, items)

    errors = _errors(draft)

    assert any("Item 2" in error and needle in error for error in errors)


def test_an_item_unit_must_match_the_product_family(
    session_factory: SessionFactory, setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, catalog = setup
    items = sample_items(catalog)
    items[2] = replace(items[2], unit_input="KG")  # chocolate is counted in UN
    draft = detailed_draft(refs, items)

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert not result.ok
    assert any("KG" in error and "Chocolate" in error for error in result.errors)
    assert expenses_of(session_factory) == []
    assert count_all_items(session_factory) == 0


def test_an_item_subgroup_must_belong_to_its_group(
    session_factory: SessionFactory, setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, catalog = setup
    items = sample_items(catalog)
    items[0] = replace(items[0], subgroup_id=catalog["choc_sub"])  # Besteira subgroup
    draft = detailed_draft(refs, items)

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert not result.ok
    assert expenses_of(session_factory) == []
    assert count_all_items(session_factory) == 0


def test_an_unknown_product_is_reported_without_saving(
    session_factory: SessionFactory, setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, catalog = setup
    items = sample_items(catalog)
    items[0] = replace(items[0], product_id=987_654)

    result = ExpenseFormViewModel(session_factory).save(detailed_draft(refs, items))

    assert not result.ok
    assert any("987654" in error for error in result.errors)
    assert expenses_of(session_factory) == []


def test_a_database_failure_while_saving_items_rolls_everything_back(
    session_factory: SessionFactory, setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    from tests.ui.person_support import InducedFailure

    refs, catalog = setup

    with InducedFailure(session_factory, "INSERT", "expense_item"):
        result = ExpenseFormViewModel(session_factory).save(
            detailed_draft(refs, sample_items(catalog))
        )

    assert not result.ok
    assert expenses_of(session_factory) == []
