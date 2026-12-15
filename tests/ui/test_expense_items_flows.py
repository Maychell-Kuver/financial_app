"""Items travel with recurrence and rateio: each generated expense gets its own.

Recurrence copies the items into every month. Rateio shares value and quantity
proportionally to each part, so the parts add back to the whole note.
"""

import pytest
from sqlalchemy.orm import Session, sessionmaker

from core.services.expense_items import sum_items
from tests.ui.item_support import (
    count_all_items,
    detailed_draft,
    items_of,
    sample_items,
    save_ok,
    seed_catalog,
)
from tests.ui.rateio_support import expenses_of, rateio_draft, seed_rateio_refs

SessionFactory = sessionmaker[Session]
MONTHS = [(2026, 12), (2027, 1), (2027, 2)]


@pytest.fixture
def setup(session_factory: SessionFactory) -> tuple[dict[str, int], dict[str, int]]:
    return seed_rateio_refs(session_factory), seed_catalog(session_factory)


def test_a_recurring_detailed_purchase_copies_the_items_into_every_month(
    session_factory: SessionFactory, setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, catalog = setup
    draft = detailed_draft(
        refs, sample_items(catalog), method="boleto", recurrence_months=3
    )

    save_ok(session_factory, draft)

    months = [expenses_of(session_factory, y, m) for y, m in MONTHS]
    assert [len(month) for month in months] == [1, 1, 1]
    for (expense,) in months:
        assert expense.total_amount == 6_000
        stored = items_of(session_factory, expense.id)
        assert [(i.quantity_base, i.amount) for i in stored] == [
            (500, 2_000), (5_000, 1_000), (6, 3_000),
        ]
    assert count_all_items(session_factory) == 9


def _rateio_detailed(
    refs: dict[str, int], catalog: dict[str, int], debtors: list[str]
):
    draft = rateio_draft(refs, debtors=debtors, method="boleto", name="Compra mercado")
    draft.detailed = True
    draft.items = sample_items(catalog)
    draft.total_amount = sum_items(draft.items)
    return draft


def test_each_rateio_part_gets_items_that_add_up_to_its_own_total(
    session_factory: SessionFactory, setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, catalog = setup

    save_ok(session_factory, _rateio_detailed(refs, catalog, ["richard"]))

    parts = expenses_of(session_factory)
    assert len(parts) == 2
    for part in parts:
        assert sum_items(items_of(session_factory, part.id)) == part.total_amount
    assert sum(p.total_amount for p in parts) == 6_000


def test_rateio_parts_keep_every_item_quantity_and_amount_in_total(
    session_factory: SessionFactory, setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, catalog = setup

    save_ok(session_factory, _rateio_detailed(refs, catalog, ["richard", "sueli"]))

    pieces = [
        item
        for part in expenses_of(session_factory)
        for item in items_of(session_factory, part.id)
    ]
    for product, quantity, amount in (
        ("meat", 500, 2_000), ("rice", 5_000, 1_000), ("choc", 6, 3_000),
    ):
        mine = [p for p in pieces if p.product_id == catalog[product]]
        assert sum(p.quantity_base for p in mine) == quantity
        assert sum(p.amount for p in mine) == amount


def test_a_rateio_without_the_owner_still_splits_items_among_the_debtors(
    session_factory: SessionFactory, setup: tuple[dict[str, int], dict[str, int]]
) -> None:
    refs, catalog = setup
    draft = _rateio_detailed(refs, catalog, ["richard", "sueli"])
    draft.split_include_owner = False

    save_ok(session_factory, draft)

    parts = expenses_of(session_factory)
    assert len(parts) == 2
    assert sum(sum_items(items_of(session_factory, p.id)) for p in parts) == 6_000
