"""Domain tests for the Vale (voucher card) dataclasses (voucher-card feature).

RED phase: ``VoucherCard`` and ``RechargeTerm`` do not exist in ``core.domain``
yet, so every test fails on the import.
"""

from dataclasses import FrozenInstanceError

import pytest

from core.domain import RechargeTerm, VoucherCard


def test_voucher_card_holds_owner_and_has_no_billing_days() -> None:
    voucher = VoucherCard(payment_method_id=4, nickname="Alelo", owner_person_id=2)

    assert (voucher.payment_method_id, voucher.nickname) == (4, "Alelo")
    assert voucher.owner_person_id == 2
    assert voucher.id is None
    assert not hasattr(voucher, "closing_day")
    assert not hasattr(voucher, "due_day")


def test_voucher_card_accepts_explicit_id() -> None:
    voucher = VoucherCard(
        payment_method_id=4, nickname="Alelo", owner_person_id=2, id=9
    )

    assert voucher.id == 9


def test_recharge_term_carries_period_amount_and_day() -> None:
    term = RechargeTerm(
        voucher_card_id=1,
        valid_from_year=2026,
        valid_from_month=12,
        amount_centavos=80_000,
        recharge_day=5,
    )

    assert (term.valid_from_year, term.valid_from_month) == (2026, 12)
    assert (term.amount_centavos, term.recharge_day) == (80_000, 5)
    assert term.id is None


def test_recharge_term_is_immutable() -> None:
    term = RechargeTerm(1, 2026, 12, 80_000, 5)

    with pytest.raises(FrozenInstanceError):
        term.amount_centavos = 1  # type: ignore[misc]


# --- consider_in_tithe / consider_in_offering (Vale counted in tithe/offering) ---


def test_voucher_card_pay_flags_default_to_false() -> None:
    voucher = VoucherCard(payment_method_id=4, nickname="Alelo", owner_person_id=2)

    assert voucher.consider_in_tithe is False
    assert voucher.consider_in_offering is False


def test_voucher_card_accepts_pay_flags_after_id() -> None:
    voucher = VoucherCard(4, "Alelo", 2, 9, True, False)

    assert voucher.id == 9
    assert (voucher.consider_in_tithe, voucher.consider_in_offering) == (True, False)
