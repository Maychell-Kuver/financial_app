"""Totals and rateio distribution of the items of a detailed purchase.

The total of the note is the sum of its items. In a rateio each part receives
its own copy of the items, scaled so that every part's items add up exactly to
that part's total and every item keeps its whole quantity across the parts.
"""

from dataclasses import replace

from core.domain import ExpenseItem


def sum_items(items: list[ExpenseItem]) -> int:
    """Total of the note in centavos.

    Example:
        >>> sum_items([])
        0
    """
    return sum(item.amount for item in items)


def _split_by_weights(value: int, weights: list[int]) -> list[int]:
    """Split ``value`` proportionally to ``weights``; the remainder goes to the first."""
    total = sum(weights)
    shares = [value * weight // total for weight in weights]
    shares[0] += value - sum(shares)
    return shares


def _amounts_matrix(items: list[ExpenseItem], part_totals: list[int]) -> list[list[int]]:
    """Amount of each item in each part, with every part adding to its total.

    Each item is first split by the parts' weights (rounded down); the leftover
    centavos are then handed to the parts that are short of their total, taking
    them from the items that still have leftovers.
    """
    total = sum(part_totals)
    floors = [[item.amount * part // total for part in part_totals] for item in items]
    leftovers = [item.amount - sum(row) for item, row in zip(items, floors)]
    for part_index, part_total in enumerate(part_totals):
        short = part_total - sum(row[part_index] for row in floors)
        for item_index, left in enumerate(leftovers):
            take = min(short, left)
            floors[item_index][part_index] += take
            leftovers[item_index] -= take
            short -= take
    return floors


def distribute_items(
    items: list[ExpenseItem], part_totals: list[int]
) -> list[list[ExpenseItem]]:
    """Give each rateio part its share of every item.

    ``part_totals`` are the parts' expense totals in centavos and must add up to
    the sum of the items. Each part's items add up to exactly its total; an item
    keeps its whole quantity across the parts (remainder on the first part).
    Pieces with no value and no quantity are dropped.

    Example:
        >>> parts = distribute_items([item_of_2000], [1000, 1000])
        >>> [sum_items(part) for part in parts]
        [1000, 1000]
    """
    if sum(part_totals) != sum_items(items) or sum(part_totals) <= 0:
        raise ValueError(
            f"Rateio inválido: as partes somam {sum(part_totals)} centavos,"
            f" mas os itens somam {sum_items(items)}."
            f" Esperado: partes {part_totals} somando {sum_items(items)}."
        )
    amounts = _amounts_matrix(items, part_totals)
    quantities = [_split_by_weights(item.quantity_base, part_totals) for item in items]
    parts: list[list[ExpenseItem]] = []
    for part_index in range(len(part_totals)):
        pieces = [
            replace(
                item,
                id=None,
                expense_id=None,
                amount=amounts[item_index][part_index],
                quantity_base=quantities[item_index][part_index],
            )
            for item_index, item in enumerate(items)
        ]
        parts.append([p for p in pieces if p.amount or p.quantity_base])
    return parts
