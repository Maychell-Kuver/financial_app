"""Shared setup for the expense-item tests (test code only).

The catalog follows the user's example: Guisado de acém (Dieta > Carne), Arroz
(Dieta > Carboidrato) and Chocolate (Besteira > Chocolate). Groups and subgroups
come from the migration seed; the products are created here.
"""

from sqlalchemy.orm import Session, sessionmaker

from core.domain import ExpenseItem
from core.services.expense_items import sum_items

from db.repositories import (
    ExpenseItemRepository,
    ItemGroupRepository,
    ItemSubgroupRepository,
    ProductRepository,
)

from tests.ui.rateio_support import rateio_draft
from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel

SessionFactory = sessionmaker[Session]


def seed_catalog(session_factory: SessionFactory) -> dict[str, int]:
    """Create the example products over the seeded groups; return every id."""
    with unit_of_work(session_factory) as session:
        groups = {g.name: g.id for g in ItemGroupRepository(session).list_records()}
        subs = {
            (s.group_id, s.name): s.id
            for s in ItemSubgroupRepository(session).list_records()
        }
        diet, treat = groups["Dieta"], groups["Besteira"]
        ids = {
            "diet": diet,
            "treat": treat,
            "meat_sub": subs[(diet, "Carne")],
            "carb_sub": subs[(diet, "Carboidrato")],
            "choc_sub": subs[(treat, "Chocolate")],
        }
        products = ProductRepository(session)
        ids["meat"] = products.create("Guisado de acém", "mass", diet, ids["meat_sub"])
        ids["rice"] = products.create("Arroz", "mass", diet, ids["carb_sub"])
        ids["choc"] = products.create("Chocolate", "count", treat, ids["choc_sub"])
        ids["milk"] = products.create("Leite", "volume", diet, ids["carb_sub"])
    return ids


def sample_items(catalog: dict[str, int]) -> list[ExpenseItem]:
    """The three items of the user's example: R$ 20,00 + R$ 10,00 + R$ 30,00."""
    return [
        ExpenseItem(
            product_id=catalog["meat"], quantity_base=500, unit_input="KG",
            amount=2_000, group_id=catalog["diet"], subgroup_id=catalog["meat_sub"],
        ),
        ExpenseItem(
            product_id=catalog["rice"], quantity_base=5_000, unit_input="KG",
            amount=1_000, group_id=catalog["diet"], subgroup_id=catalog["carb_sub"],
        ),
        ExpenseItem(
            product_id=catalog["choc"], quantity_base=6, unit_input="UN",
            amount=3_000, group_id=catalog["treat"], subgroup_id=catalog["choc_sub"],
        ),
    ]


def detailed_draft(
    refs: dict[str, int],
    items: list[ExpenseItem],
    *,
    method: str = "pix",
    **overrides: object,
) -> ExpenseDraft:
    """A non-split detailed draft whose total is the sum of ``items``."""
    draft = rateio_draft(refs, debtors=[], method=method, name="Compra mercado")
    draft.split = False
    draft.split_debtor_ids = []
    draft.detailed = True
    draft.items = list(items)
    draft.total_amount = sum_items(items)
    for key, value in overrides.items():
        setattr(draft, key, value)
    return draft


def save_ok(session_factory: SessionFactory, draft: ExpenseDraft) -> int:
    """Save through the real viewmodel and return the first expense id."""
    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors
    assert result.expense_id is not None
    return result.expense_id


def items_of(session_factory: SessionFactory, expense_id: int) -> list[ExpenseItem]:
    """Items stored for an expense, in insertion order."""
    with unit_of_work(session_factory) as session:
        return ExpenseItemRepository(session).list_by_expense(expense_id)


def count_all_items(session_factory: SessionFactory) -> int:
    """How many expense_item rows exist, whatever the expense."""
    from sqlalchemy import text

    with unit_of_work(session_factory) as session:
        return session.execute(text("SELECT COUNT(*) FROM expense_item")).scalar_one()
