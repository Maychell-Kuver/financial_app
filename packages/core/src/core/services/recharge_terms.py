"""Pick the Vale recharge term in force for a month."""

from collections.abc import Iterable

from core.domain import RechargeTerm


def current_term(
    terms: Iterable[RechargeTerm], year: int, month: int
) -> RechargeTerm | None:
    """Return the term with the latest ``valid_from`` not after (year, month).

    ``None`` when no term has started yet. The input is not modified and its
    order is irrelevant.

    Example:
        >>> old = RechargeTerm(1, 2026, 1, 50_000, 3)
        >>> new = RechargeTerm(1, 2026, 7, 90_000, 5)
        >>> current_term([new, old], 2026, 6) is old
        True
    """
    started = [t for t in terms if _start(t) <= (year, month)]
    return max(started, key=_start, default=None)


def _start(term: RechargeTerm) -> tuple[int, int]:
    return (term.valid_from_year, term.valid_from_month)
