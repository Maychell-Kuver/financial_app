"""Group and subgroup totals of each category, for the report dropdown (no Qt).

A detailed purchase has items, each classified in a group and a subgroup. The
report counts an installment of the month, not the whole note, so every item
enters with its share of that installment (``prorate_amounts``). For a debtor
part the installment is its open amount, which ``period_entries`` already
puts in ``SpendEntry.amount``. Spending without items stays visible as the
"Sem itens detalhados" row, so the groups always add up to the category total.
"""

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from core.domain import ExpenseItem

from db.repositories import (
    ExpenseItemRepository,
    ItemGroupRepository,
    ItemSubgroupRepository,
)

from ui.dto import GroupShare, SubgroupShare
from ui.formatting import centavos_to_reais_str
from ui.viewmodels.category_spending import SpendEntry, format_tenths_of_percent

NO_ITEMS_LABEL = "Sem itens detalhados"
_NO_GROUP_LABEL = "Sem grupo"
_NO_SUBGROUP_LABEL = "Sem subgrupo"
_PERCENT_UNITS = 1000  # tenths of a percent, as in category_spending

# group id -> subgroup id -> centavos
_Leaves = dict[int, dict[int, int]]


@dataclass
class _Tally:
    """What one category collected: classified centavos and the rest."""

    leaves: _Leaves = field(default_factory=dict)
    without_items: int = 0
    total: int = 0


def prorate_amounts(item_amounts: list[int], installment_amount: int) -> list[int]:
    """Share of ``installment_amount`` that each item represents, summing exactly.

    Uses the largest-remainder method so cents never get lost or invented.
    Raises ``ValueError`` when the items sum to nothing.

    Example:
        >>> prorate_amounts([2_000, 1_000, 3_000], 3_000)
        [1000, 500, 1500]
    """
    total = sum(item_amounts)
    if total <= 0:
        raise ValueError(
            f"Itens inválidos: {item_amounts!r} somam {total} centavos."
            f" Esperado: soma > 0 para ratear {installment_amount} centavos."
        )
    quotients = [divmod(amount * installment_amount, total) for amount in item_amounts]
    shares = [quotient for quotient, _ in quotients]
    by_remainder = sorted(range(len(shares)), key=lambda i: -quotients[i][1])
    for index in by_remainder[: installment_amount - sum(shares)]:
        shares[index] += 1
    return shares


def _add_entry(tally: _Tally, amount: int, items: list[ExpenseItem]) -> None:
    """Count one entry: prorated by item when it has items, else as the rest."""
    tally.total += amount
    if sum(item.amount for item in items) <= 0:
        tally.without_items += amount
        return
    shares = prorate_amounts([item.amount for item in items], amount)
    for item, share in zip(items, shares):
        subgroups = tally.leaves.setdefault(item.group_id, {})
        subgroups[item.subgroup_id] = subgroups.get(item.subgroup_id, 0) + share


def _tally_by_category(
    entries: list[SpendEntry], items_by_expense: dict[int, list[ExpenseItem]]
) -> dict[int, _Tally]:
    """One tally per category, in the order the categories first appear."""
    tallies: dict[int, _Tally] = {}
    for entry in entries:
        tally = tallies.setdefault(entry.expense.category_id, _Tally())
        items = items_by_expense.get(entry.expense.id, []) if entry.expense.id else []
        _add_entry(tally, entry.amount, items)
    return tallies


def _percent(amount: int, total: int) -> str:
    """``amount`` as a pt-BR percent of ``total``, rounded to a tenth."""
    return format_tenths_of_percent((2 * amount * _PERCENT_UNITS + total) // (2 * total))


def _subgroup_shares(
    subgroups: dict[int, int], names: dict[int, str], total: int
) -> tuple[SubgroupShare, ...]:
    """Subgroup rows, largest first (ties by name)."""
    rows = [(names.get(sid, _NO_SUBGROUP_LABEL), cents) for sid, cents in subgroups.items()]
    rows.sort(key=lambda row: (-row[1], row[0]))
    return tuple(
        SubgroupShare(label, cents, centavos_to_reais_str(cents), _percent(cents, total))
        for label, cents in rows
    )


def _group_shares(
    tally: _Tally, group_names: dict[int, str], subgroup_names: dict[int, str]
) -> tuple[GroupShare, ...]:
    """Group rows largest first, then the "Sem itens detalhados" row last."""
    groups = [
        (
            group_names.get(group_id, _NO_GROUP_LABEL),
            sum(subgroups.values()),
            _subgroup_shares(subgroups, subgroup_names, tally.total),
        )
        for group_id, subgroups in tally.leaves.items()
    ]
    groups.sort(key=lambda group: (-group[1], group[0]))
    rows = [_group_row(label, cents, tally.total, subs) for label, cents, subs in groups]
    if tally.without_items > 0:
        rows.append(_group_row(NO_ITEMS_LABEL, tally.without_items, tally.total, ()))
    return tuple(rows)


def _group_row(
    label: str, cents: int, total: int, subgroups: tuple[SubgroupShare, ...]
) -> GroupShare:
    """One display row of a group (or of the rest without items)."""
    return GroupShare(label, cents, centavos_to_reais_str(cents), _percent(cents, total), subgroups)


def load_breakdown(
    session: Session, entries: list[SpendEntry]
) -> dict[int, tuple[GroupShare, ...]]:
    """Read the items and catalog names, then ``breakdown_by_category``.

    Inactive groups and subgroups keep their names (old items keep their label).

    Example:
        >>> load_breakdown(session, period_entries(session, 2026, 12)).keys()
        dict_keys([7])
    """
    repository = ExpenseItemRepository(session)
    ids = {entry.expense.id for entry in entries if entry.expense.id is not None}
    items = {expense_id: repository.list_by_expense(expense_id) for expense_id in ids}
    groups = {g.id: g.name for g in ItemGroupRepository(session).list_records()}
    subgroups = {s.id: s.name for s in ItemSubgroupRepository(session).list_records()}
    return breakdown_by_category(entries, items, groups, subgroups)


def breakdown_by_category(
    entries: list[SpendEntry],
    items_by_expense: dict[int, list[ExpenseItem]],
    group_names: dict[int, str],
    subgroup_names: dict[int, str],
) -> dict[int, tuple[GroupShare, ...]]:
    """Group rows per category id; categories without any item are left out.

    Example:
        >>> breakdown_by_category(entries, items, {1: "Dieta"}, {10: "Carne"})[7][0].label
        'Dieta'
    """
    tallies = _tally_by_category(entries, items_by_expense)
    return {
        category_id: _group_shares(tally, group_names, subgroup_names)
        for category_id, tally in tallies.items()
        if tally.leaves
    }
