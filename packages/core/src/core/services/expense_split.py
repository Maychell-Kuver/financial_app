"""Equal-split service for shared Expense objects.

Splits a single `Expense` into N+1 sibling parts (one owner + N debtors; the
owner's part is optional), assigns each part a common `group_id`, and preserves
all shared fields from the base expense.
"""

import uuid

from core.domain import Expense


def _generate_group_id() -> int:
    """Return a positive 31-bit integer suitable for use as a group_id.

    Uses the lower 31 bits of a UUID4 so the value always fits in a
    signed 32-bit column.

    Example:
        >>> gid = _generate_group_id()
        >>> 0 <= gid <= 0x7FFF_FFFF
        True
    """
    return uuid.uuid4().int & 0x7FFF_FFFF


def _build_expense_part(
    base: Expense,
    debtor_id: int | None,
    amount: int,
    group_id: int,
) -> Expense:
    """Construct one sibling Expense from a base expense.

    Copies all shared fields from *base* and overrides `total_amount`,
    `debtor_id`, and `group_id`.  If *base* already has a `group_id` set
    (not None), that value is reused so existing groups are not broken.

    Args:
        base: The source expense whose shared fields are copied.
        debtor_id: Person responsible for this part; None means the owner.
        amount: Monetary amount in centavos for this part.
        group_id: Fallback group identifier when base.group_id is None.

    Example:
        >>> part = _build_expense_part(base_expense, debtor_id=2, amount=25000, group_id=99)
        >>> part.debtor_id
        2
        >>> part.total_amount
        25000
    """
    resolved_group_id = base.group_id if base.group_id is not None else group_id
    return Expense(
        name=base.name,
        total_amount=amount,
        ref_month=base.ref_month,
        ref_year=base.ref_year,
        person_id=base.person_id,
        category_id=base.category_id,
        payment_method_id=base.payment_method_id,
        total_installments=base.total_installments,
        purchase_date=base.purchase_date,
        modality=base.modality,
        debtor_id=debtor_id,
        group_id=resolved_group_id,
    )


def _validate_split_args(debtor_ids: list[int], total_amount: int) -> None:
    """Raise ValueError for invalid split arguments.

    Args:
        debtor_ids: Must contain at least one debtor ID.
        total_amount: Must be a positive integer (> 0).

    Raises:
        ValueError: If debtor_ids is empty or total_amount <= 0.

    Example:
        >>> _validate_split_args([1], 1000)  # no error
        >>> _validate_split_args([], 1000)   # raises ValueError
    """
    if not debtor_ids:
        raise ValueError(
            f"debtor_ids must not be empty; received: {debtor_ids!r}"
        )
    if total_amount <= 0:
        raise ValueError(
            f"total_amount must be a positive integer (> 0); "
            f"received: {total_amount!r}"
        )


def _participant_debtor_ids(
    debtor_ids: list[int], include_owner: bool
) -> list[int | None]:
    """Debtor id of each part in output order; None is the owner's own part."""
    if include_owner:
        return [None, *debtor_ids]
    return list(debtor_ids)


def split_expense(
    base_expense: Expense,
    debtor_ids: list[int],
    total_amount: int,
    include_owner: bool = True,
) -> list[Expense]:
    """Split an expense equally among the owner (optional) and N debtors.

    Divides `total_amount` into `N + 1` parts (`N` when `include_owner` is
    False) where N = len(debtor_ids). The integer remainder goes to the first
    part (the owner's, or the first debtor's when the owner is left out) so the
    parts always sum exactly to `total_amount`.

    Args:
        base_expense: Template expense whose shared fields are copied.
        debtor_ids: IDs of the people sharing the cost (at least one).
        total_amount: Total amount in centavos to split (must be > 0).
        include_owner: When False the owner has no part (rateio among debtors
            only); `person_id` stays the owner on every part.

    Returns:
        With the owner: N + 1 Expense objects, index 0 the owner's part
        (debtor_id=None) and 1..N the debtors in order. Without the owner:
        N Expense objects, one per debtor in order.

    Raises:
        ValueError: If debtor_ids is empty or total_amount <= 0.

    Example:
        >>> parts = split_expense(base, debtor_ids=[2], total_amount=50000)
        >>> parts[0].total_amount, parts[0].debtor_id
        (25000, None)
        >>> parts[1].total_amount, parts[1].debtor_id
        (25000, 2)
        >>> only = split_expense(base, [2, 3], 9000, include_owner=False)
        >>> [p.debtor_id for p in only]
        [2, 3]
    """
    _validate_split_args(debtor_ids, total_amount)

    part_debtors = _participant_debtor_ids(debtor_ids, include_owner)
    base_amount, remainder = divmod(total_amount, len(part_debtors))
    group_id = _generate_group_id()

    # The first part absorbs the remainder to preserve the sum invariant.
    return [
        _build_expense_part(
            base=base_expense,
            debtor_id=debtor_id,
            amount=base_amount + (remainder if index == 0 else 0),
            group_id=group_id,
        )
        for index, debtor_id in enumerate(part_debtors)
    ]


def _validate_unequal_parts(
    parts: list[tuple[int | None, int]],
    expected_total: int,
) -> None:
    """Raise ValueError for invalid unequal-split parts.

    Args:
        parts: Non-empty list of (debtor_id, amount) tuples.
        expected_total: The sum all amounts must equal.

    Raises:
        ValueError: If parts is empty, any amount is <= 0, or the sum
            of amounts doesn't match expected_total.

    Example:
        >>> _validate_unequal_parts([(None, 30000), (2, 20000)], 50000)  # ok
        >>> _validate_unequal_parts([], 50000)  # raises ValueError
    """
    if not parts:
        raise ValueError("parts must not be empty")

    for _, amount in parts:
        if amount <= 0:
            raise ValueError(
                f"each amount in parts must be > 0; received: {amount!r}"
            )

    received_sum = sum(amount for _, amount in parts)
    if received_sum != expected_total:
        diff = received_sum - expected_total
        raise ValueError(
            f"sum of parts ({received_sum}) does not match expected total "
            f"({expected_total}); difference: {diff:+d}"
        )


def split_expense_unequal(
    base_expense: Expense,
    parts: list[tuple[int | None, int]],
) -> list[Expense]:
    """Split an expense into unequal parts with explicit amounts per debtor.

    Each entry in `parts` is a ``(debtor_id, amount)`` tuple.  The amounts
    must sum exactly to ``base_expense.total_amount``.  A single shared
    ``group_id`` is generated (or inherited from ``base_expense.group_id``)
    and assigned to every returned Expense.

    Args:
        base_expense: Template expense whose shared fields are copied.
        parts: Non-empty list of ``(debtor_id, amount)`` pairs in the
            desired output order.

    Returns:
        A list of Expense objects, one per entry in *parts*, in the same order.

    Raises:
        ValueError: If parts is empty, any amount is <= 0, or the amounts
            do not sum to ``base_expense.total_amount``.

    Example:
        >>> parts = [(None, 30000), (2, 20000)]
        >>> result = split_expense_unequal(base, parts)
        >>> [e.total_amount for e in result]
        [30000, 20000]
        >>> result[0].debtor_id, result[1].debtor_id
        (None, 2)
    """
    _validate_unequal_parts(parts, base_expense.total_amount)

    group_id = _generate_group_id()

    return [
        _build_expense_part(
            base=base_expense,
            debtor_id=debtor_id,
            amount=amount,
            group_id=group_id,
        )
        for debtor_id, amount in parts
    ]
