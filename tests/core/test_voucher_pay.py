"""Tests for core.services.voucher_pay: tithe/offering coming from Vale recharges."""

from decimal import Decimal

from core.services.voucher_pay import (
    VoucherPayInput,
    VoucherPayLine,
    net_after_vouchers,
    total_recharge,
    voucher_pay_line,
    voucher_pay_lines,
)


def _vale(
    label: str = "Swile - Alimentação",
    recharge: int = 10_000,
    tithe: bool = True,
    offering: bool = True,
) -> VoucherPayInput:
    return VoucherPayInput(label, recharge, tithe, offering)


def test_example_user_vale_with_five_percent_offering() -> None:
    # Recarga R$ 100,00: dízimo R$ 10,00; oferta 5% de R$ 90,00 = R$ 4,50.
    lines = voucher_pay_lines([_vale(recharge=10_000)], True, True, 5)

    assert lines == [VoucherPayLine("Swile - Alimentação", Decimal("1000"), Decimal("450"))]


def test_vale_flagged_only_for_tithe_has_no_offering() -> None:
    lines = voucher_pay_lines([_vale(offering=False)], True, True, 5)

    assert lines == [VoucherPayLine("Swile - Alimentação", Decimal("1000"), Decimal("0"))]


def test_vale_flagged_only_for_offering_has_no_tithe() -> None:
    # Sem dízimo a oferta incide sobre a recarga inteira: 5% de R$ 100,00.
    lines = voucher_pay_lines([_vale(tithe=False)], True, True, 5)

    assert lines == [VoucherPayLine("Swile - Alimentação", Decimal("0"), Decimal("500"))]


def test_vale_without_any_flag_is_left_out() -> None:
    assert voucher_pay_lines([_vale(tithe=False, offering=False)], True, True, 5) == []


def test_person_who_is_not_tither_ignores_the_tithe_flag() -> None:
    lines = voucher_pay_lines([_vale()], False, True, 5)

    assert lines == [VoucherPayLine("Swile - Alimentação", Decimal("0"), Decimal("500"))]


def test_person_who_is_not_offerer_ignores_the_offering_flag() -> None:
    lines = voucher_pay_lines([_vale()], True, False, 5)

    assert lines == [VoucherPayLine("Swile - Alimentação", Decimal("1000"), Decimal("0"))]


def test_neither_role_leaves_every_vale_out() -> None:
    assert voucher_pay_lines([_vale()], False, False, 5) == []


def test_zero_percent_offering_and_no_tithe_leaves_the_vale_out() -> None:
    assert voucher_pay_lines([_vale(tithe=False)], True, True, 0) == []


def test_tithe_and_offering_round_up_to_the_centavo() -> None:
    # R$ 123,45: dízimo 1234,5 -> 1235; oferta 7% de 11110 = 777,7 -> 778.
    lines = voucher_pay_lines([_vale(recharge=12_345)], True, True, 7)

    assert lines == [VoucherPayLine("Swile - Alimentação", Decimal("1235"), Decimal("778"))]


def test_every_vale_gets_its_own_line_in_order() -> None:
    first = _vale("Alelo", 10_000, offering=False)
    second = _vale("Sodexo", 20_000, tithe=False)

    lines = voucher_pay_lines([first, second], True, True, 10)

    assert lines == [
        VoucherPayLine("Alelo", Decimal("1000"), Decimal("0")),
        VoucherPayLine("Sodexo", Decimal("0"), Decimal("2000")),
    ]


def test_net_after_vouchers_subtracts_tithe_and_offering_of_every_line() -> None:
    lines = [
        VoucherPayLine("Alelo", Decimal("1000"), Decimal("450")),
        VoucherPayLine("Sodexo", Decimal("0"), Decimal("500")),
    ]

    assert net_after_vouchers(Decimal("100000"), lines) == Decimal("98050")


def test_net_after_vouchers_without_lines_is_unchanged() -> None:
    assert net_after_vouchers(Decimal("36651.4"), []) == Decimal("36651.4")


# --- voucher_pay_line / total_recharge --------------------------------------


def test_single_line_keeps_a_vale_with_nothing_to_pay() -> None:
    line = voucher_pay_line(_vale(tithe=False, offering=False), True, True, 5)

    assert line == VoucherPayLine("Swile - Alimentação", Decimal("0"), Decimal("0"))


def test_single_line_for_someone_with_no_role_is_zero() -> None:
    assert voucher_pay_line(_vale(), False, False, 5) == VoucherPayLine(
        "Swile - Alimentação", Decimal("0"), Decimal("0")
    )


def test_single_line_matches_the_filtered_list() -> None:
    vale = _vale(recharge=12_345)

    assert [voucher_pay_line(vale, True, True, 7)] == voucher_pay_lines([vale], True, True, 7)


def test_total_recharge_sums_every_vale_whatever_its_marks() -> None:
    vales = [_vale("Alelo", 10_000, False, False), _vale("Sodexo", 25_050, True, True)]

    assert total_recharge(vales) == Decimal("35050")


def test_total_recharge_without_vales_is_zero() -> None:
    assert total_recharge([]) == Decimal("0")
