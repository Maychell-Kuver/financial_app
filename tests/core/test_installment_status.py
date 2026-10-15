from tests.conftest import make_installment, make_payment
from core.services.installment_status import is_paid, outstanding_balance


def test_single_payment_fully_pays_installment():
    """A single payment equal to the installment amount marks it as paid with zero balance."""
    installment = make_installment(amount=10_000)
    payments = [make_payment(amount=10_000)]

    assert is_paid(installment, payments) is True
    assert outstanding_balance(installment, payments) == 0


def test_no_payments_is_open():
    """An installment with no payments is unpaid with the full amount outstanding."""
    installment = make_installment(amount=10_000)

    assert is_paid(installment, []) is False
    assert outstanding_balance(installment, []) == 10_000


def test_exact_payment_is_paid():
    """A payment exactly matching a 25_000 installment is considered fully paid."""
    installment = make_installment(amount=25_000)
    payments = [make_payment(amount=25_000)]

    assert is_paid(installment, payments) is True
    assert outstanding_balance(installment, payments) == 0

import pytest


def test_partial_payment_is_open():
    """A single payment less than the installment amount leaves it open with a remaining balance."""
    installment = make_installment(amount=10_000)
    payments = [make_payment(amount=4_000)]

    assert is_paid(installment, payments) is False
    assert outstanding_balance(installment, payments) == 6_000


def test_two_partial_payments_sum_to_full():
    """Two payments that together equal the installment amount fully pay it."""
    installment = make_installment(amount=10_000)
    payments = [make_payment(amount=5_000), make_payment(amount=5_000)]

    assert is_paid(installment, payments) is True
    assert outstanding_balance(installment, payments) == 0


def test_overpayment_is_paid():
    """A payment exceeding the installment amount still marks it as paid."""
    installment = make_installment(amount=10_000)
    payments = [make_payment(amount=12_000)]

    assert is_paid(installment, payments) is True


def test_outstanding_balance_no_payments():
    """An installment with no payments has an outstanding balance equal to its full amount."""
    installment = make_installment(amount=5_000)

    assert outstanding_balance(installment, []) == 5_000


def test_outstanding_balance_clamps_to_zero_on_overpayment():
    """outstanding_balance never goes negative — overpayment clamps to zero."""
    installment = make_installment(amount=10_000)
    payments = [make_payment(amount=15_000)]

    assert outstanding_balance(installment, payments) == 0


def test_invalid_installment_amount_raises():
    """is_paid raises ValueError when the installment amount is 0 (below accepted range).

    The error message must contain the offending value and the accepted range.
    """
    installment = make_installment(amount=0)

    with pytest.raises(ValueError, match=r"installment\.amount=0.*\[1,\s*999999999\]"):
        is_paid(installment, [])


def test_invalid_payment_amount_raises():
    """is_paid raises ValueError when a payment amount is 0 (below accepted range).

    The error message must contain the offending value and the accepted range.
    """
    installment = make_installment()
    payment = make_payment(amount=0)

    with pytest.raises(ValueError, match=r"payment\.amount=0.*\[1,\s*999999999\]"):
        is_paid(installment, [payment])


# Feature: tdd-core-financialapp, Property 2: outstanding_balance is never negative
from hypothesis import given, settings
from hypothesis import strategies as st


@settings(max_examples=200)
@given(
    installment_amount=st.integers(min_value=1, max_value=999_999_999),
    payment_amounts=st.lists(
        st.integers(min_value=1, max_value=999_999_999),
        min_size=0, max_size=10
    ),
)
def test_outstanding_balance_never_negative(installment_amount, payment_amounts):
    """Property 2: outstanding_balance is always >= 0 for any valid amounts.

    **Validates: Requirements 3.4, 3.5**
    """
    installment = make_installment(amount=installment_amount)
    payments = [make_payment(amount=a) for a in payment_amounts]
    result = outstanding_balance(installment, payments)
    assert result >= 0

# Feature: tdd-core-financialapp, Property 1: is_paid <=> outstanding_balance == 0
@settings(max_examples=200)
@given(
    installment_amount=st.integers(min_value=1, max_value=999_999_999),
    payment_amounts=st.lists(
        st.integers(min_value=1, max_value=999_999_999),
        min_size=0, max_size=10
    ),
)
def test_is_paid_iff_outstanding_balance_zero(installment_amount, payment_amounts):
    """Property 1: is_paid(i, p) == (outstanding_balance(i, p) == 0) for all valid inputs.

    Validates: Requirements 3.8
    """
    installment = make_installment(amount=installment_amount)
    payments = [make_payment(amount=a) for a in payment_amounts]
    assert is_paid(installment, payments) == (outstanding_balance(installment, payments) == 0)
