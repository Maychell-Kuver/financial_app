"""Item rules of ExpenseFormViewModel: shape checks, reference checks, persistence.

A detailed purchase carries ``draft.items`` and its total is their sum. The shape
checks are pure (no Qt, no database) and run in ``validate``; the reference checks
read the catalog inside the session ``save`` will write with, so a stale combo
(an unknown product, a unit that does not fit the product, a subgroup of another
group) is reported instead of reaching the database.
"""

from sqlalchemy.orm import Session

from core.domain import ExpenseItem
from core.services.expense_items import distribute_items, sum_items
from core.services.units import unit_family

from db.repositories import (
    ExpenseItemRepository,
    ItemSubgroupRepository,
    ProductRepository,
)

from ui.dto import ExpenseDraft


def check_items_present(draft: ExpenseDraft) -> str | None:
    """A detailed purchase needs at least one item."""
    if not draft.detailed or draft.items:
        return None
    return "Compra detalhada sem itens: informe ao menos um item."


def _value_problems(item: ExpenseItem) -> list[str]:
    """Describe what is not positive in one item, naming the value."""
    problems = []
    if item.quantity_base <= 0:
        problems.append(f"quantidade {item.quantity_base}")
    if item.amount <= 0:
        problems.append(f"valor {item.amount}")
    return problems


def check_items_values(draft: ExpenseDraft) -> str | None:
    """Every item needs a quantity and a value above zero (one line per item)."""
    if not draft.detailed:
        return None
    lines = [
        f"Item {position} inválido: {', '.join(problems)}."
        " Informe um valor maior que zero."
        for position, item in enumerate(draft.items, start=1)
        if (problems := _value_problems(item))
    ]
    return "\n".join(lines) or None


def check_items_total(draft: ExpenseDraft) -> str | None:
    """The total of the note must be the sum of its items."""
    if not draft.detailed or not draft.items:
        return None
    total = sum_items(draft.items)
    if draft.total_amount == total:
        return None
    return (
        f"Total inválido: {draft.total_amount} centavos, mas os itens somam {total}."
        " O total da nota deve ser a soma dos itens."
    )


def _item_reference_errors(
    position: int,
    item: ExpenseItem,
    products: ProductRepository,
    subgroups: ItemSubgroupRepository,
) -> list[str]:
    """Catalog problems of one item: product, unit family and subgroup/group."""
    errors = []
    product = products.get(item.product_id)
    if product is None:
        errors.append(f"Produto não encontrado no item {position}: id {item.product_id}.")
    else:
        errors.extend(_unit_errors(position, item, product.name, product.unit_family))
    subgroup = subgroups.get(item.subgroup_id)
    if subgroup is None or subgroup.group_id != item.group_id:
        errors.append(
            f"Subgrupo {item.subgroup_id} não pertence ao grupo {item.group_id}"
            f" no item {position}."
        )
    return errors


def _unit_errors(
    position: int, item: ExpenseItem, product_name: str, product_family: str
) -> list[str]:
    """The item's unit must exist and belong to the product's unit family."""
    try:
        family = unit_family(item.unit_input)
    except ValueError as error:
        return [f"{error} (item {position})"]
    if family == product_family:
        return []
    return [
        f"Unidade {item.unit_input!r} incompatível com o produto {product_name!r}"
        f" no item {position}: o produto usa unidades de {product_family}."
    ]


def check_items_references(session: Session, draft: ExpenseDraft) -> list[str]:
    """Check every item of a detailed draft against the catalog; empty means valid.

    Inactive products and groups still pass: editing an old purchase must not
    break because its product was deactivated later.
    """
    if not draft.detailed:
        return []
    products, subgroups = ProductRepository(session), ItemSubgroupRepository(session)
    errors: list[str] = []
    for position, item in enumerate(draft.items, start=1):
        errors.extend(_item_reference_errors(position, item, products, subgroups))
    return errors


def persist_items(session: Session, expense_id: int, draft: ExpenseDraft) -> None:
    """Store the draft's items for one expense (nothing for a simple purchase)."""
    if draft.detailed and draft.items:
        ExpenseItemRepository(session).add_many(expense_id, draft.items)


def items_per_part(draft: ExpenseDraft, part_totals: list[int]) -> list[list[ExpenseItem]]:
    """Each rateio part's share of the items (empty lists for a simple purchase)."""
    if not draft.detailed or not draft.items:
        return [[] for _ in part_totals]
    return distribute_items(draft.items, part_totals)
