"""Rule tests for core.services.auto_payment.is_auto_paid.

RED phase: the module does not exist yet. Immediate-payment methods (cash,
voucher, debit card, pix) are born paid; pix with several installments pays only
the installment whose competence equals the expense's reference month.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.services.auto_payment import is_auto_paid

MONTH_YEAR = tuple[int, int]
EXPENSE_REF: MONTH_YEAR = (11, 2026)


def _paid(
    method: str,
    modality: str | None = None,
    total: int = 1,
    installment_ref: MONTH_YEAR = EXPENSE_REF,
) -> bool:
    return is_auto_paid(method, modality, total, installment_ref, EXPENSE_REF)


@pytest.mark.parametrize(
    ("method", "modality", "total"),
    [
        ("cash", None, 1),
        ("cash", None, 3),
        ("voucher", None, 1),
        ("card", "debit", 1),
        ("card", "debit", 4),
        ("pix", None, 1),
    ],
)
def test_immediate_methods_are_paid(method: str, modality: str | None, total: int) -> None:
    assert _paid(method, modality, total, installment_ref=(1, 2027)) is True


def test_pix_installments_pay_only_the_reference_month() -> None:
    assert _paid("pix", total=3, installment_ref=(11, 2026)) is True
    assert _paid("pix", total=3, installment_ref=(12, 2026)) is False
    assert _paid("pix", total=3, installment_ref=(11, 2027)) is False


@pytest.mark.parametrize(
    ("method", "modality"),
    [("boleto", None), ("card", "credit"), ("card", None)],
)
def test_deferred_methods_are_pending(method: str, modality: str | None) -> None:
    assert _paid(method, modality) is False


def test_unknown_method_error_names_the_value() -> None:
    with pytest.raises(ValueError, match="'cheque'"):
        _paid("cheque")


@given(
    total=st.integers(min_value=1, max_value=24),
    month=st.integers(min_value=1, max_value=12),
    year=st.integers(min_value=2020, max_value=2040),
    method=st.sampled_from(["boleto", "card"]),
)
def test_boleto_and_credit_are_never_paid(
    total: int, month: int, year: int, method: str
) -> None:
    modality = None if method == "boleto" else "credit"
    assert is_auto_paid(method, modality, total, (month, year), (month, year)) is False
