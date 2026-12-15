"""ExpenseItemRepository and the cascade of items when an expense is deleted."""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.domain import ExpenseItem

from db.repositories import (
    ExpenseItemRepository,
    ExpenseRepository,
    ItemGroupRepository,
    ItemSubgroupRepository,
    ProductRepository,
)

from tests.db.delete_support import add_expense, seed_refs


def seed_catalog(session: Session) -> dict[str, int]:
    """One group, subgroup and two products; return their ids."""
    group_id = ItemGroupRepository(session).create("Dieta teste")
    sub_id = ItemSubgroupRepository(session).create(group_id, "Carne teste")
    products = ProductRepository(session)
    return {
        "group": group_id,
        "subgroup": sub_id,
        "meat": products.create("Guisado teste", "mass", group_id, sub_id),
        "rice": products.create("Arroz teste", "mass", group_id, sub_id),
    }


def make_item(catalog: dict[str, int], product: str = "meat", **kwargs: object) -> ExpenseItem:
    defaults: dict = {
        "product_id": catalog[product],
        "quantity_base": 500,
        "unit_input": "KG",
        "amount": 2_000,
        "group_id": catalog["group"],
        "subgroup_id": catalog["subgroup"],
    }
    return ExpenseItem(**{**defaults, **kwargs})


def test_add_many_returns_items_with_ids_and_the_expense(session: Session) -> None:
    refs, catalog = seed_refs(session), seed_catalog(session)
    expense_id = add_expense(session, refs)

    saved = ExpenseItemRepository(session).add_many(
        expense_id, [make_item(catalog), make_item(catalog, "rice", amount=1_000)]
    )

    assert [i.expense_id for i in saved] == [expense_id, expense_id]
    assert all(i.id is not None for i in saved)


def test_list_by_expense_round_trips_every_field_in_insertion_order(
    session: Session,
) -> None:
    refs, catalog = seed_refs(session), seed_catalog(session)
    expense_id = add_expense(session, refs)
    other_id = add_expense(session, refs, "outro")
    repo = ExpenseItemRepository(session)
    repo.add_many(expense_id, [make_item(catalog), make_item(catalog, "rice", amount=1_000)])
    repo.add_many(other_id, [make_item(catalog, amount=7)])

    found = repo.list_by_expense(expense_id)

    assert [(i.product_id, i.quantity_base, i.unit_input, i.amount) for i in found] == [
        (catalog["meat"], 500, "KG", 2_000),
        (catalog["rice"], 500, "KG", 1_000),
    ]
    assert {(i.group_id, i.subgroup_id) for i in found} == {
        (catalog["group"], catalog["subgroup"])
    }


def test_list_by_expense_of_a_plain_expense_is_empty(session: Session) -> None:
    refs = seed_refs(session)

    assert ExpenseItemRepository(session).list_by_expense(add_expense(session, refs)) == []


def test_replace_for_expense_swaps_the_items(session: Session) -> None:
    refs, catalog = seed_refs(session), seed_catalog(session)
    expense_id = add_expense(session, refs)
    repo = ExpenseItemRepository(session)
    repo.add_many(expense_id, [make_item(catalog), make_item(catalog, "rice")])

    repo.replace_for_expense(expense_id, [make_item(catalog, amount=99)])

    found = repo.list_by_expense(expense_id)
    assert [(i.product_id, i.amount) for i in found] == [(catalog["meat"], 99)]


def test_delete_by_expense_removes_only_that_expenses_items(session: Session) -> None:
    refs, catalog = seed_refs(session), seed_catalog(session)
    mine, other = add_expense(session, refs), add_expense(session, refs, "outro")
    repo = ExpenseItemRepository(session)
    repo.add_many(mine, [make_item(catalog), make_item(catalog, "rice")])
    repo.add_many(other, [make_item(catalog)])

    removed = repo.delete_by_expense(mine)

    assert removed == 2
    assert repo.list_by_expense(mine) == []
    assert len(repo.list_by_expense(other)) == 1


def test_deleting_an_expense_deletes_its_items(session: Session) -> None:
    refs, catalog = seed_refs(session), seed_catalog(session)
    expense_id = add_expense(session, refs)
    items = ExpenseItemRepository(session)
    items.add_many(expense_id, [make_item(catalog)])

    ExpenseRepository(session).delete(expense_id)

    assert items.list_by_expense(expense_id) == []


def test_a_negative_amount_is_rejected_by_the_database(session: Session) -> None:
    refs, catalog = seed_refs(session), seed_catalog(session)
    expense_id = add_expense(session, refs)

    with pytest.raises(IntegrityError):
        ExpenseItemRepository(session).add_many(
            expense_id, [make_item(catalog, amount=-1)]
        )


def test_an_unknown_product_is_rejected_by_the_database(session: Session) -> None:
    refs, catalog = seed_refs(session), seed_catalog(session)
    expense_id = add_expense(session, refs)

    with pytest.raises(IntegrityError):
        ExpenseItemRepository(session).add_many(
            expense_id, [make_item(catalog, product_id=987_654)]
        )
