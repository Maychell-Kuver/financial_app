"""The report legend as a two-level dropdown: category > group > subgroup (no widgets).

Same idea as the rateio rows of the expenses table (``ui.expense_grouping``): a
set of open keys plus a pure ``flatten`` that lists what to show. A category
with ``groups`` carries a mark (▸ closed, ▾ open); its groups are indented one
level and its subgroups two. Children have no color swatch (``slice`` is None).

Keys use the category label (unique among categories) instead of an id because
``CategorySlice`` does not carry one.
"""

from dataclasses import dataclass

from ui.dto import CategorySlice, GroupShare
from ui.disclosure import CHILD_INDENT, COLLAPSED_MARK, EXPANDED_MARK

LegendKey = tuple[str, ...]  # ("cat", category) or ("grp", category, group)


@dataclass(frozen=True)
class LegendRow:
    """One legend row; ``key`` is None when the row cannot be opened."""

    key: LegendKey | None
    label: str
    amount_display: str
    percent_display: str
    slice: CategorySlice | None = None
    # The installment of a creditor-grouping row (selectable, payable); else None.
    installment_id: int | None = None


def _mark(key: LegendKey, expanded: set[LegendKey]) -> str:
    """The disclosure mark of an openable row."""
    return EXPANDED_MARK if key in expanded else COLLAPSED_MARK


def _group_rows(
    category: CategorySlice, group: GroupShare, expanded: set[LegendKey]
) -> list[LegendRow]:
    """A group row, followed by its subgroups when the group is open."""
    if not group.subgroups:
        label = CHILD_INDENT + group.label
        return [
            LegendRow(
                None, label, group.amount_display, group.percent_display,
                installment_id=group.installment_id,
            )
        ]
    key: LegendKey = ("grp", category.category_label, group.label)
    label = CHILD_INDENT + _mark(key, expanded) + group.label
    rows = [LegendRow(key, label, group.amount_display, group.percent_display)]
    if key not in expanded:
        return rows
    indent = CHILD_INDENT * 2
    rows.extend(
        LegendRow(None, indent + sub.label, sub.amount_display, sub.percent_display)
        for sub in group.subgroups
    )
    return rows


def _category_rows(category: CategorySlice, expanded: set[LegendKey]) -> list[LegendRow]:
    """A category row, followed by its groups when the category is open."""
    amount, percent = category.amount_display, category.percent_display
    if not category.groups:
        return [LegendRow(None, category.category_label, amount, percent, category)]
    key: LegendKey = ("cat", category.category_label)
    label = _mark(key, expanded) + category.category_label
    rows = [LegendRow(key, label, amount, percent, category)]
    if key in expanded:
        for group in category.groups:
            rows.extend(_group_rows(category, group, expanded))
    return rows


def flatten_legend(slices: list[CategorySlice], expanded: set[LegendKey]) -> list[LegendRow]:
    """The legend rows to display, each open entry followed by its children.

    A group key in ``expanded`` is ignored while its category is closed.

    Example:
        >>> [r.label for r in flatten_legend([casa], {("cat", "Casa")})]
        ['▾ Casa', '      ▸ Dieta']
    """
    rows: list[LegendRow] = []
    for category in slices:
        rows.extend(_category_rows(category, expanded))
    return rows
