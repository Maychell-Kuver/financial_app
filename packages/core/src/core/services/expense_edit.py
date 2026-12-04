"""Plan the edit of one installment of an expense (pure, no I/O).

The user edits the amount and/or due date of the installment they clicked and
picks a scope: only that installment, or that one and every later one. This
module decides which installments change and to what, keeping the installments
that must not be touched (protected ones, e.g. manually paid) out of the plan
and reporting them so the UI can warn the user.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from core.domain import Installment

EditScope = Literal["only_this", "this_and_following"]

# Same day cap the creation schedule uses, so a plan shifted from the 31st never
# lands on a day missing from a short month.
_MAX_FOLLOWING_DAY = 28


@dataclass(frozen=True)
class InstallmentChange:
    """The new values of one installment that the edit rewrites."""

    installment_id: int
    number: int
    amount: int
    due_date: date
    reference_month: int
    reference_year: int


@dataclass(frozen=True)
class EditPlan:
    """What an installment edit changes.

    ``skipped_numbers`` lists protected installments that would have changed;
    ``total_amount`` is the expense total after the plan is applied.
    """

    changes: tuple[InstallmentChange, ...]
    skipped_numbers: tuple[int, ...]
    total_amount: int


def _find_clicked(installments: Sequence[Installment], clicked_id: int) -> Installment:
    """Return the clicked installment or raise naming the missing id."""
    for installment in installments:
        if installment.id == clicked_id:
            return installment
    known = [i.id for i in installments]
    raise ValueError(
        f"clicked_id={clicked_id!r} is not among the expense installments {known!r}"
    )


def _targets(
    installments: Sequence[Installment], clicked: Installment, scope: EditScope
) -> list[Installment]:
    """Installments the scope reaches, ordered by number."""
    ordered = sorted(installments, key=lambda i: i.number)
    if scope == "only_this":
        return [clicked]
    return [i for i in ordered if i.number >= clicked.number]


def _add_months(start: date, months: int) -> date:
    """Move ``start`` forward ``months`` months, capping the day at 28."""
    index = (start.month - 1) + months
    day = min(start.day, _MAX_FOLLOWING_DAY)
    return date(start.year + index // 12, index % 12 + 1, day)


def _due_date_for(
    target: Installment, clicked: Installment, new_due_date: date
) -> date:
    """Due date of a target: the new date, shifted by its distance to the clicked."""
    if new_due_date == clicked.due_date:
        return target.due_date
    steps = target.number - clicked.number
    return new_due_date if steps == 0 else _add_months(new_due_date, steps)


def _reference_for(
    target: Installment, due_date: date, follow_due_month: bool
) -> tuple[int, int]:
    """Competence of a target after the edit (month, year)."""
    if follow_due_month and due_date != target.due_date:
        return due_date.month, due_date.year
    month = target.reference_month or target.due_date.month
    year = target.reference_year or target.due_date.year
    return month, year


def _change_for(
    target: Installment,
    clicked: Installment,
    new_amount: int,
    new_due_date: date,
    follow_due_month: bool,
) -> InstallmentChange | None:
    """Build the change of one target, or None when nothing differs."""
    amount = new_amount if new_amount != clicked.amount else target.amount
    due_date = _due_date_for(target, clicked, new_due_date)
    if amount == target.amount and due_date == target.due_date:
        return None
    month, year = _reference_for(target, due_date, follow_due_month)
    return InstallmentChange(target.id or 0, target.number, amount, due_date, month, year)


def plan_installment_edit(
    installments: Sequence[Installment],
    *,
    clicked_id: int,
    new_amount: int,
    new_due_date: date,
    scope: EditScope,
    protected_ids: frozenset[int],
    total_amount: int,
    follow_due_month: bool,
) -> EditPlan:
    """Decide which installments change when ``clicked_id`` is edited.

    ``new_amount``/``new_due_date`` are the values typed for the clicked
    installment; a value equal to the clicked one's current value means "not
    edited" and leaves every target's own value alone. ``follow_due_month``
    moves the competence with the due date (non-credit methods); credit keeps it.

    Example:
        >>> plan = plan_installment_edit(
        ...     installments, clicked_id=3, new_amount=12_000,
        ...     new_due_date=date(2027, 1, 10), scope="this_and_following",
        ...     protected_ids=frozenset({4}), total_amount=60_000,
        ...     follow_due_month=False)
        >>> plan.skipped_numbers
        (4,)

    Raises:
        ValueError: ``clicked_id`` is not one of ``installments``.
    """
    clicked = _find_clicked(installments, clicked_id)
    changes: list[InstallmentChange] = []
    skipped: list[int] = []
    for target in _targets(installments, clicked, scope):
        change = _change_for(target, clicked, new_amount, new_due_date, follow_due_month)
        if change is None:
            continue
        if target.id in protected_ids:
            skipped.append(target.number)
        else:
            changes.append(change)
    delta = _amount_delta(installments, changes)
    return EditPlan(tuple(changes), tuple(skipped), total_amount + delta)


def _amount_delta(
    installments: Sequence[Installment], changes: Sequence[InstallmentChange]
) -> int:
    """Sum of (new - old) amounts over the applied changes."""
    old = {i.id: i.amount for i in installments}
    return sum(c.amount - old[c.installment_id] for c in changes)
