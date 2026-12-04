"""Pure validation of the Vale form (voucher-card feature).

RED phase: ``ui.viewmodels.voucher_validation`` and the Voucher DTOs do not
exist yet. Rules: nickname 1..50 chars, owner required, amount in reais > 0,
recharge day 1..31, "valid from" as MM/AAAA (month 1..12, 4-digit year).
"""

import pytest

from ui.dto import VoucherFormValues
from ui.viewmodels.voucher_validation import (
    NICKNAME_MAX_LENGTH,
    ValidatedVoucher,
    validate_voucher_form,
)


def _form(
    nickname: str = "Alelo Refeição",
    owner_id: int | None = 1,
    amount: str = "800,00",
    recharge_day: str = "5",
    valid_from: str = "12/2026",
) -> VoucherFormValues:
    return VoucherFormValues(nickname, owner_id, amount, recharge_day, valid_from)


def test_valid_form_returns_trimmed_parsed_values_and_no_errors() -> None:
    voucher, errors = validate_voucher_form(
        _form(" Alelo ", 7, " R$ 1.234,56 ", " 05 ", " 01/2027 ")
    )

    assert errors == ()
    assert voucher == ValidatedVoucher(
        nickname="Alelo",
        owner_id=7,
        amount_centavos=123_456,
        recharge_day=5,
        valid_from_year=2027,
        valid_from_month=1,
    )


@pytest.mark.parametrize("day", ["1", "31"])
def test_boundary_days_are_accepted(day: str) -> None:
    voucher, errors = validate_voucher_form(_form(recharge_day=day))

    assert errors == () and voucher is not None and voucher.recharge_day == int(day)


def test_nickname_of_max_length_is_accepted() -> None:
    _, errors = validate_voucher_form(_form(nickname="x" * NICKNAME_MAX_LENGTH))

    assert errors == ()


@pytest.mark.parametrize(
    ("form", "field", "received"),
    [
        (_form(nickname=""), "nickname", ""),
        (_form(nickname="   "), "nickname", "   "),
        (_form(nickname="x" * 51), "nickname", "x" * 51),
        (_form(owner_id=None), "owner", "None"),
        (_form(amount=""), "amount", ""),
        (_form(amount="abc"), "amount", "abc"),
        (_form(amount="0"), "amount", "0"),
        (_form(amount="0,00"), "amount", "0,00"),
        (_form(amount="10,123"), "amount", "10,123"),
        (_form(recharge_day="0"), "recharge_day", "0"),
        (_form(recharge_day="32"), "recharge_day", "32"),
        (_form(recharge_day=""), "recharge_day", ""),
        (_form(recharge_day="٣"), "recharge_day", "٣"),
        (_form(valid_from=""), "valid_from", ""),
        (_form(valid_from="13/2026"), "valid_from", "13/2026"),
        (_form(valid_from="00/2026"), "valid_from", "00/2026"),
        (_form(valid_from="12/26"), "valid_from", "12/26"),
        (_form(valid_from="2026-12"), "valid_from", "2026-12"),
        (_form(valid_from="12/2026/1"), "valid_from", "12/2026/1"),
    ],
)
def test_invalid_field_yields_one_error_naming_field_and_received_value(
    form: VoucherFormValues, field: str, received: str
) -> None:
    voucher, errors = validate_voucher_form(form)

    assert voucher is None
    assert [e.field for e in errors] == [field]
    assert received in errors[0].message


def test_error_messages_state_the_expected_shape() -> None:
    _, errors = validate_voucher_form(_form(amount="abc", recharge_day="40", valid_from="x"))

    messages = {e.field: e.message for e in errors}
    assert "esperado" in messages["recharge_day"] and "1 a 31" in messages["recharge_day"]
    assert "MM/AAAA" in messages["valid_from"]
    assert "esperado" in messages["amount"].lower() or "formato" in messages["amount"].lower()


def test_every_invalid_field_is_reported_in_form_order() -> None:
    _, errors = validate_voucher_form(
        VoucherFormValues("", None, "x", "0", "99/99")
    )

    assert [e.field for e in errors] == [
        "nickname", "owner", "amount", "recharge_day", "valid_from",
    ]
