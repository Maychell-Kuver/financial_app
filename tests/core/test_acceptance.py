"""End-to-end canonical acceptance test — the "Airbnb Chalé" scenario (task 12.1).

Exercises all three services working together on the canonical case:
a 50 000-centavo expense split equally between the responsible person (Sueli)
and one debtor (Pai), a single-installment credit due date, and payment
status for both the fully-paid and the unpaid installment.

Covers Requirements 8.1, 8.2, 8.3, 8.4.
"""

from datetime import date

from core.services.due_date import calculate_due_dates
from core.services.expense_split import split_expense
from core.services.installment_status import is_paid, outstanding_balance
from tests.conftest import make_card, make_expense, make_installment, make_payment


def test_airbnb_split_produces_two_expenses_with_correct_amounts() -> None:
    """Splitting the 50 000 Airbnb expense between Sueli and Pai yields two 25 000 parts.

    Req 8.1: split_expense(base, [2], 50000) returns exactly 2 sibling expenses,
    each with total_amount=25000 and the same non-None group_id.
    """
    base = make_expense(total_amount=50_000, ref_month=9, ref_year=2026)
    result = split_expense(base, debtor_ids=[2], total_amount=50_000)

    assert len(result) == 2
    assert result[0].total_amount == 25_000
    assert result[1].total_amount == 25_000
    assert result[0].group_id is not None
    assert result[0].group_id == result[1].group_id


def test_airbnb_split_due_dates() -> None:
    """A single-installment credit purchase in September 2026 is due 2026-10-10.

    Req 8.2: calculate_due_dates(9, 2026, 1, card) with due_day=10 → [date(2026, 10, 10)].
    """
    card = make_card(due_day=10)
    result = calculate_due_dates(ref_month=9, ref_year=2026, total_installments=1, card=card)

    assert result == [date(2026, 10, 10)]


def test_airbnb_sueli_paid_in_two_steps() -> None:
    """Sueli settles her 25 000 share with two payments (10 000 + 15 000).

    Req 8.3: the installment becomes paid with a zero outstanding balance.
    """
    installment = make_installment(amount=25_000)
    payments = [make_payment(amount=10_000), make_payment(amount=15_000)]

    assert is_paid(installment, payments) is True
    assert outstanding_balance(installment, payments) == 0


def test_airbnb_pai_still_owes() -> None:
    """Pai makes no payment, so his 25 000 share remains fully outstanding.

    Req 8.4: with no payments the installment is unpaid and owes the full amount.
    """
    installment = make_installment(amount=25_000)

    assert is_paid(installment, []) is False
    assert outstanding_balance(installment, []) == 25_000


def test_12_installments_full_calendar() -> None:
    """A 12-installment credit purchase in September 2026 spans Oct 2026 to Sep 2027.

    Extends the canonical scenario across a full installment calendar: parcela 1 is
    due 2026-10-10 and parcela 12 is due 2027-09-10.
    """
    card = make_card(due_day=10)
    result = calculate_due_dates(ref_month=9, ref_year=2026, total_installments=12, card=card)

    assert len(result) == 12
    assert result[0] == date(2026, 10, 10)
    assert result[11] == date(2027, 9, 10)
