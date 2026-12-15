"""Editing and deleting a detailed purchase.

Editing replaces the items and recalculates the total, following the scope
rules the edit already has: what the scope does not reach is left as it was.
"""

from dataclasses import replace

import pytest
from sqlalchemy.orm import Session, sessionmaker

from core.domain import ExpenseItem
from core.services.expense_items import sum_items
from tests.ui.edit_support import (  # noqa: F401  (refs is a fixture)
    installment_amounts,
    installment_ids,
    refs,
    stored_expense,
)
from tests.ui.item_support import (
    count_all_items,
    items_of,
    sample_items,
    seed_catalog,
)
from ui.viewmodels.expense_delete import ExpenseDeleteViewModel
from ui.viewmodels.expense_edit import ExpenseEditViewModel
from ui.viewmodels.expense_form import ExpenseFormViewModel

SessionFactory = sessionmaker[Session]


def _detailed_draft(refs: dict[str, int], items: list[ExpenseItem], installments: int = 1):
    from tests.ui.edit_support import edit_draft

    total = sum_items(items)
    draft = edit_draft(
        refs, "boleto", name="Compra mercado", amount=total // installments,
        installments=installments,
    )
    draft.total_amount = total
    draft.detailed = True
    draft.items = list(items)
    return draft


def _create(
    session_factory: SessionFactory, refs: dict[str, int], items: list[ExpenseItem],
    installments: int = 1,
) -> int:
    result = ExpenseFormViewModel(session_factory).save(
        _detailed_draft(refs, items, installments)
    )
    assert result.ok, result.errors
    return result.expense_id


@pytest.fixture
def catalog(session_factory: SessionFactory, refs: dict[str, int]) -> dict[str, int]:
    return seed_catalog(session_factory)


def test_load_returns_the_items_of_the_edited_expense(
    session_factory: SessionFactory, refs: dict[str, int], catalog: dict[str, int]
) -> None:
    expense_id = _create(session_factory, refs, sample_items(catalog))
    clicked = installment_ids(session_factory, expense_id)[0]

    target = ExpenseEditViewModel(session_factory).load(clicked)

    assert [i.product_id for i in target.items] == [
        catalog["meat"], catalog["rice"], catalog["choc"],
    ]


def test_load_of_a_simple_expense_has_no_items(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    from tests.ui.edit_support import create_expense

    expense_id = create_expense(session_factory, refs, "boleto")
    clicked = installment_ids(session_factory, expense_id)[0]

    assert ExpenseEditViewModel(session_factory).load(clicked).items == ()


def test_editing_the_items_replaces_them_and_updates_the_total(
    session_factory: SessionFactory, refs: dict[str, int], catalog: dict[str, int]
) -> None:
    items = sample_items(catalog)
    expense_id = _create(session_factory, refs, items)
    clicked = installment_ids(session_factory, expense_id)[0]
    new_items = [replace(items[1], quantity_base=2_000, amount=400)]
    draft = _detailed_draft(refs, new_items)

    result = ExpenseEditViewModel(session_factory).save(clicked, draft, "only_this")

    assert result.ok, result.errors
    stored = items_of(session_factory, expense_id)
    assert [(i.product_id, i.quantity_base, i.amount) for i in stored] == [
        (catalog["rice"], 2_000, 400)
    ]
    assert stored_expense(session_factory, expense_id).total_amount == 400
    assert installment_amounts(session_factory, expense_id) == [400]


def test_editing_a_plan_for_all_installments_spreads_the_new_total(
    session_factory: SessionFactory, refs: dict[str, int], catalog: dict[str, int]
) -> None:
    items = sample_items(catalog)
    expense_id = _create(session_factory, refs, items, installments=3)
    clicked = installment_ids(session_factory, expense_id)[0]
    new_items = [replace(items[0], amount=9_000)]
    draft = _detailed_draft(refs, new_items, installments=3)

    result = ExpenseEditViewModel(session_factory).save(clicked, draft, "all")

    assert result.ok, result.errors
    assert installment_amounts(session_factory, expense_id) == [3_000, 3_000, 3_000]
    assert [i.amount for i in items_of(session_factory, expense_id)] == [9_000]


def test_an_invalid_item_on_edit_changes_nothing(
    session_factory: SessionFactory, refs: dict[str, int], catalog: dict[str, int]
) -> None:
    items = sample_items(catalog)
    expense_id = _create(session_factory, refs, items)
    clicked = installment_ids(session_factory, expense_id)[0]
    bad = [replace(items[0], amount=0)]

    result = ExpenseEditViewModel(session_factory).save(
        clicked, _detailed_draft(refs, bad), "only_this"
    )

    assert not result.ok
    assert len(items_of(session_factory, expense_id)) == 3
    assert stored_expense(session_factory, expense_id).total_amount == 6_000


def test_editing_a_simple_expense_never_touches_items(
    session_factory: SessionFactory, refs: dict[str, int], catalog: dict[str, int]
) -> None:
    from tests.ui.edit_support import create_expense, edit_draft

    expense_id = create_expense(session_factory, refs, "boleto")
    clicked = installment_ids(session_factory, expense_id)[0]
    draft = edit_draft(refs, "boleto", name="Novo nome")

    result = ExpenseEditViewModel(session_factory).save(clicked, draft, "only_this")

    assert result.ok, result.errors
    assert items_of(session_factory, expense_id) == []


def test_deleting_a_detailed_expense_deletes_its_items(
    session_factory: SessionFactory, refs: dict[str, int], catalog: dict[str, int]
) -> None:
    expense_id = _create(session_factory, refs, sample_items(catalog))
    clicked = installment_ids(session_factory, expense_id)[0]
    assert count_all_items(session_factory) == 3

    result = ExpenseDeleteViewModel(session_factory).delete(clicked, "only_this")

    assert result.ok, result.errors
    assert count_all_items(session_factory) == 0


def test_deleting_one_installment_of_a_plan_keeps_the_items(
    session_factory: SessionFactory, refs: dict[str, int], catalog: dict[str, int]
) -> None:
    expense_id = _create(session_factory, refs, sample_items(catalog), installments=3)
    clicked = installment_ids(session_factory, expense_id)[2]

    result = ExpenseDeleteViewModel(session_factory).delete(clicked, "only_this")

    assert result.ok, result.errors
    assert len(items_of(session_factory, expense_id)) == 3


def test_deleting_a_whole_plan_deletes_the_items(
    session_factory: SessionFactory, refs: dict[str, int], catalog: dict[str, int]
) -> None:
    expense_id = _create(session_factory, refs, sample_items(catalog), installments=3)
    clicked = installment_ids(session_factory, expense_id)[0]

    result = ExpenseDeleteViewModel(session_factory).delete(clicked, "all")

    assert result.ok, result.errors
    assert count_all_items(session_factory) == 0
