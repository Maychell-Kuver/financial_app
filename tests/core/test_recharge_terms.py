"""Tests for core.services.recharge_terms.current_term (voucher-card feature).

RED phase: the module does not exist yet. ``current_term`` picks the term in
force for a (year, month): the one with the greatest ``valid_from`` that is not
after that month; ``None`` when no term has started yet.
"""

import random

from core.domain import RechargeTerm
from core.services.recharge_terms import current_term


def _term(year: int, month: int, amount: int = 1_000, day: int = 5) -> RechargeTerm:
    return RechargeTerm(
        voucher_card_id=1,
        valid_from_year=year,
        valid_from_month=month,
        amount_centavos=amount,
        recharge_day=day,
    )


def test_no_terms_returns_none() -> None:
    assert current_term([], 2026, 12) is None


def test_month_before_first_term_returns_none() -> None:
    assert current_term([_term(2026, 6)], 2026, 5) is None


def test_month_equal_to_valid_from_uses_that_term() -> None:
    term = _term(2026, 6)

    assert current_term([term], 2026, 6) is term


def test_picks_most_recent_term_not_after_the_month() -> None:
    old, new = _term(2026, 1, 500), _term(2026, 7, 900)

    assert current_term([old, new], 2026, 6) is old
    assert current_term([old, new], 2026, 7) is new
    assert current_term([old, new], 2027, 1) is new


def test_future_terms_are_ignored() -> None:
    now, future = _term(2026, 3, 500), _term(2027, 1, 900)

    assert current_term([now, future], 2026, 12) is now


def test_year_boundary_compares_year_before_month() -> None:
    dec, jan = _term(2026, 12, 500), _term(2027, 1, 900)

    assert current_term([dec, jan], 2026, 12) is dec
    assert current_term([jan, dec], 2027, 1) is jan


def test_input_order_does_not_matter() -> None:
    terms = [_term(2026, m, m * 100) for m in range(1, 13)]
    shuffled = terms[:]
    random.Random(7).shuffle(shuffled)

    assert current_term(shuffled, 2026, 9) == terms[8]


def test_input_list_is_not_mutated() -> None:
    terms = [_term(2026, 7), _term(2026, 1)]
    snapshot = list(terms)

    current_term(terms, 2026, 12)

    assert terms == snapshot
