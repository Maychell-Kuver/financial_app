"""unused_amount: what is left of a budget after spending, and any overspend."""

from ui.viewmodels.unused_amounts import Unused, unused_amount


def test_remaining_is_available_minus_spent() -> None:
    assert unused_amount(available=100_000, spent=10_000) == Unused(remaining=90_000, excess=0)


def test_overspending_leaves_nothing_and_reports_excess() -> None:
    assert unused_amount(available=100_000, spent=120_000) == Unused(remaining=0, excess=20_000)


def test_spending_exactly_the_budget_leaves_zero_without_excess() -> None:
    assert unused_amount(available=5_000, spent=5_000) == Unused(remaining=0, excess=0)


def test_no_budget_and_no_spending() -> None:
    assert unused_amount(available=0, spent=0) == Unused(remaining=0, excess=0)


def test_spending_without_budget_is_all_excess() -> None:
    assert unused_amount(available=0, spent=700) == Unused(remaining=0, excess=700)
