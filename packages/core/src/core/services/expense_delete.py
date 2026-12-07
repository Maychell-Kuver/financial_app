"""Plan the deletion of installments of an expense (pure, no I/O).

The user deletes the installment they clicked and picks a scope: only that one,
that one and the following ones, or the whole plan. This module decides which
installments disappear, how the survivors are renumbered (so the plan stays
1..N without gaps) and what the expense becomes: its new installment count and
total, or its removal when nothing is left.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from core.domain import Installment

DeleteScope = Literal["only_this", "this_and_following", "all"]

_SCOPES: tuple[str, ...] = ("only_this", "this_and_following", "all")


@dataclass(frozen=True)
class DeletionPlan:
    """What a deletion does to one expense.

    ``renumber`` pairs a surviving installment id with its new number;
    ``total_installments`` and ``total_amount`` describe the expense after the
    deletion (both 0 when ``delete_expense`` is True).
    """

    delete_installment_ids: tuple[int, ...]
    renumber: tuple[tuple[int, int], ...]
    total_installments: int
    total_amount: int
    delete_expense: bool


def _find_clicked(installments: Sequence[Installment], clicked_id: int) -> Installment:
    """Return the clicked installment or raise naming the missing id."""
    for installment in installments:
        if installment.id == clicked_id:
            return installment
    known = [i.id for i in installments]
    raise ValueError(
        f"clicked_id={clicked_id!r} is not among the expense installments {known!r}"
    )


def _removed(
    ordered: Sequence[Installment], clicked: Installment, scope: DeleteScope
) -> list[Installment]:
    """The installments the scope removes, in plan order."""
    if scope == "all":
        return list(ordered)
    if scope == "this_and_following":
        return [i for i in ordered if i.number >= clicked.number]
    return [clicked]


def _renumbering(survivors: Sequence[Installment]) -> tuple[tuple[int, int], ...]:
    """(id, new number) for each survivor whose position in the plan moved."""
    return tuple(
        (survivor.id or 0, position)
        for position, survivor in enumerate(survivors, start=1)
        if survivor.number != position
    )


def plan_deletion(
    installments: Sequence[Installment], clicked_id: int, scope: DeleteScope
) -> DeletionPlan:
    """Plan the removal of ``clicked_id`` (and more, per ``scope``) from a plan.

    Example:
        >>> plan = plan_deletion(six_installments, clicked_id=3, scope="only_this")
        >>> plan.delete_installment_ids, plan.total_installments
        ((3,), 5)

    Raises:
        ValueError: ``scope`` is unknown or ``clicked_id`` is not in the plan.
    """
    if scope not in _SCOPES:
        raise ValueError(f"scope={scope!r} is not one of {_SCOPES!r}")
    ordered = sorted(installments, key=lambda i: i.number)
    removed = _removed(ordered, _find_clicked(ordered, clicked_id), scope)
    removed_ids = {i.id for i in removed}
    survivors = [i for i in ordered if i.id not in removed_ids]
    return DeletionPlan(
        delete_installment_ids=tuple(i.id or 0 for i in removed),
        renumber=_renumbering(survivors),
        total_installments=len(survivors),
        total_amount=sum(i.amount for i in survivors),
        delete_expense=not survivors,
    )
