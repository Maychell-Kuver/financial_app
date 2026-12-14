"""Group the parts of a rateio into one expandable summary row (pure logic, no Qt).

A rateio is stored as one expense per participant sharing a ``group_id``. The
table shows one synthetic summary ``InstallmentRow`` per (rateio, installment
number); its ``parts`` are the real rows, listed under it when expanded.

Grouping runs AFTER the filter, so a summary only covers the parts that passed.
"""

from collections.abc import Iterable
from dataclasses import replace

from ui.dto import InstallmentRow
from ui.expense_sort import STATUS_ORDER
from ui.formatting import centavos_to_reais_str, date_to_br

GroupKey = tuple[int, int]

_DEBTOR_SEPARATOR = "; "


def group_key(row: InstallmentRow) -> GroupKey | None:
    """The (group_id, installment number) a row belongs to; None if not in a rateio.

    Example:
        >>> group_key(plain_row) is None
        True
    """
    if row.group_id is None:
        return None
    return (row.group_id, row.installment_number)


def is_summary(row: InstallmentRow) -> bool:
    """True for the synthetic row that stands for a rateio's parts."""
    return bool(row.parts)


def _worst_status(parts: Iterable[InstallmentRow]) -> str:
    """The most urgent status among the parts (Vencido, then Pendente, then Pago)."""
    return min((p.status for p in parts), key=lambda s: STATUS_ORDER.get(s, len(STATUS_ORDER)))


def _debtors_text(parts: tuple[InstallmentRow, ...]) -> str:
    """The debtors' names joined by ``; ``; the owner's part has no debtor."""
    names = [p.debtor_label for p in parts if p.debtor_label]
    return _DEBTOR_SEPARATOR.join(names)


def _people_text(parts: tuple[InstallmentRow, ...]) -> str:
    """Every participant's name joined by ``; ``, the owner's part included."""
    names = [p.person_label for p in parts if p.person_label]
    return _DEBTOR_SEPARATOR.join(names)


def _paid_text(parts: tuple[InstallmentRow, ...]) -> str:
    """Status text of a summary, e.g. "1 de 2 pagas"."""
    paid = sum(1 for p in parts if p.status == "Pago")
    return f"{paid} de {len(parts)} pagas"


def _summarize(parts: tuple[InstallmentRow, ...]) -> InstallmentRow:
    """One summary row: the first part's identity with the parts' totals."""
    total = sum(p.amount_cents for p in parts)
    due = min((p.due_date for p in parts if p.due_date is not None), default=None)
    return replace(
        parts[0],
        amount_cents=total,
        amount_display=centavos_to_reais_str(total),
        due_date=due,
        due_date_display=date_to_br(due) if due else parts[0].due_date_display,
        debtor_label=_debtors_text(parts),
        person_label=_people_text(parts),
        status=_paid_text(parts),
        sort_status=_worst_status(parts),
        parts=parts,
    )


def group_rows(rows: list[InstallmentRow]) -> list[InstallmentRow]:
    """Replace each rateio's parts by one summary, placed where its first part was.

    Rows outside a rateio pass through untouched. A rateio with a single visible
    part (after filtering) still becomes a summary of that part.

    Example:
        >>> [r.name for r in group_rows([part_a, part_b, plain])]
        ['Airbnb', 'Plain']
    """
    buckets: dict[GroupKey, list[InstallmentRow]] = {}
    for row in rows:
        key = group_key(row)
        if key is not None:
            buckets.setdefault(key, []).append(row)
    entries: list[InstallmentRow] = []
    emitted: set[GroupKey] = set()
    for row in rows:
        key = group_key(row)
        if key is None:
            entries.append(row)
        elif key not in emitted:
            emitted.add(key)
            entries.append(_summarize(tuple(buckets[key])))
    return entries


def flatten(
    entries: list[InstallmentRow], expanded: set[GroupKey]
) -> list[InstallmentRow]:
    """The rows to display: each expanded summary is followed by its parts.

    Example:
        >>> flatten(group_rows(parts), {(7, 1)})  # summary, then each part
    """
    shown: list[InstallmentRow] = []
    for entry in entries:
        shown.append(entry)
        if is_summary(entry) and group_key(entry) in expanded:
            shown.extend(entry.parts)
    return shown
