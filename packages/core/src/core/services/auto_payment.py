"""Decide which installments are born paid (immediate-payment methods).

Cash, Vale (voucher) and debit card settle on the spot, so every installment is
paid. Pix is also immediate, but when it is split into several installments only
the one whose competence equals the expense reference month is paid; the later
ones stay pending. Boleto and credit card are never auto-paid.
"""

MonthYear = tuple[int, int]  # (month 1-12, year)

_ALWAYS_PAID_TYPES = frozenset({"cash", "voucher"})
# A debt to a person stays open until the user gives the baixa by hand.
_NEVER_PAID_TYPES = frozenset({"boleto", "person_debt"})


def _card_is_paid(modality: str | None) -> bool:
    """Only the debit modality of a card settles immediately."""
    return modality == "debit"


def _pix_is_paid(
    total_installments: int, installment_ref: MonthYear, expense_ref: MonthYear
) -> bool:
    """A single pix is paid; an installment pix pays only the reference month."""
    return total_installments == 1 or installment_ref == expense_ref


def is_auto_paid(
    payment_method_type: str,
    modality: str | None,
    total_installments: int,
    installment_ref: MonthYear,
    expense_ref: MonthYear,
) -> bool:
    """Return True when an installment must be registered already paid.

    Example:
        >>> is_auto_paid("pix", None, 3, (12, 2026), (11, 2026))
        False
        >>> is_auto_paid("cash", None, 3, (12, 2026), (11, 2026))
        True

    Raises:
        ValueError: ``payment_method_type`` is not a known payment method type.
    """
    if payment_method_type in _ALWAYS_PAID_TYPES:
        return True
    if payment_method_type in _NEVER_PAID_TYPES:
        return False
    if payment_method_type == "card":
        return _card_is_paid(modality)
    if payment_method_type == "pix":
        return _pix_is_paid(total_installments, installment_ref, expense_ref)
    raise ValueError(
        f"unknown payment method type: {payment_method_type!r};"
        " expected 'cash', 'pix', 'boleto', 'card', 'voucher' or 'person_debt'"
    )
