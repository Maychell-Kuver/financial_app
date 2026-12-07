"""split_spending: salary spending plus the spending of each Vale (by payment method)."""

from core.domain import Expense

from ui.viewmodels.category_spending import SpendEntry
from ui.viewmodels.month_report import split_spending

ALELO, SODEXO, PIX = 4, 5, 1


def _entry(amount: int, method_id: int, debtor_id: int | None = None) -> SpendEntry:
    expense = Expense(
        name="Compra",
        total_amount=amount,
        ref_month=4,
        ref_year=2033,
        person_id=1,
        category_id=1,
        payment_method_id=method_id,
        total_installments=1,
        debtor_id=debtor_id,
    )
    return SpendEntry(expense, amount)


def test_each_vale_gets_its_own_spending() -> None:
    entries = [_entry(1_000, ALELO), _entry(2_000, SODEXO), _entry(500, ALELO)]

    salary, by_vale = split_spending(entries, frozenset({ALELO, SODEXO}), False)

    assert salary == 0
    assert by_vale == {ALELO: 1_500, SODEXO: 2_000}


def test_non_vale_spending_goes_to_the_salary() -> None:
    entries = [_entry(3_000, PIX), _entry(1_000, ALELO)]

    assert split_spending(entries, frozenset({ALELO}), False) == (3_000, {ALELO: 1_000})


def test_vale_without_spending_is_absent() -> None:
    assert split_spending([_entry(3_000, PIX)], frozenset({ALELO}), False) == (3_000, {})


def test_debtor_entries_are_left_out_when_unchecked() -> None:
    entries = [_entry(1_000, ALELO, debtor_id=9), _entry(2_000, PIX, debtor_id=9)]

    assert split_spending(entries, frozenset({ALELO}), False) == (0, {})


def test_debtor_entries_count_when_checked() -> None:
    entries = [_entry(1_000, ALELO, debtor_id=9), _entry(2_000, PIX, debtor_id=9)]

    assert split_spending(entries, frozenset({ALELO}), True) == (2_000, {ALELO: 1_000})
