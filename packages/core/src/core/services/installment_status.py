from core.domain import Installment, Payment

_AMOUNT_MIN = 1
_AMOUNT_MAX = 999_999_999


def _validate_amounts(installment: Installment, payments: list[Payment]) -> None:
    """Raise ValueError if any amount is outside [1, 999_999_999].

    Checks the installment amount first, then each payment in order.
    The error message includes the offending value and the accepted range.

    Example:
        >>> _validate_amounts(Installment(..., amount=0, ...), [])
        ValueError: installment.amount=0 is outside the accepted range [1, 999_999_999]
    """
    if not (_AMOUNT_MIN <= installment.amount <= _AMOUNT_MAX):
        raise ValueError(
            f"installment.amount={installment.amount!r} is outside the accepted range"
            f" [{_AMOUNT_MIN}, {_AMOUNT_MAX}]"
        )
    for payment in payments:
        if not (_AMOUNT_MIN <= payment.amount <= _AMOUNT_MAX):
            raise ValueError(
                f"payment.amount={payment.amount!r} is outside the accepted range"
                f" [{_AMOUNT_MIN}, {_AMOUNT_MAX}]"
            )


def is_paid(installment: Installment, payments: list[Payment]) -> bool:
    """Return True when the total paid is >= installment.amount.

    Calls _validate_amounts before any calculation.

    Example:
        >>> is_paid(Installment(..., amount=10_000, ...), [Payment(..., amount=10_000)])
        True
    """
    _validate_amounts(installment, payments)
    total_paid = sum(p.amount for p in payments)
    return total_paid >= installment.amount


def outstanding_balance(installment: Installment, payments: list[Payment]) -> int:
    """Return max(0, installment.amount - sum(payments)).

    Never returns a negative value — overpayments clamp to zero.
    Calls _validate_amounts before any calculation.

    Example:
        >>> outstanding_balance(Installment(..., amount=10_000, ...), [Payment(..., amount=4_000)])
        6000
    """
    _validate_amounts(installment, payments)
    total_paid = sum(p.amount for p in payments)
    return max(0, installment.amount - total_paid)
