"""Pure arithmetic for the "not used" part of a budget (salary or Vale)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Unused:
    """What is left of a budget, or by how much it was exceeded (centavos).

    Never negative: when spending passes the budget, ``remaining`` is 0 and the
    difference is in ``excess``.
    """

    remaining: int
    excess: int


def unused_amount(available: int, spent: int) -> Unused:
    """Return what remains of ``available`` after ``spent``, plus any excess.

    Example:
        >>> unused_amount(available=100_000, spent=10_000)
        Unused(remaining=90000, excess=0)
        >>> unused_amount(available=100_000, spent=120_000)
        Unused(remaining=0, excess=20000)
    """
    difference = available - spent
    return Unused(remaining=max(difference, 0), excess=max(-difference, 0))
