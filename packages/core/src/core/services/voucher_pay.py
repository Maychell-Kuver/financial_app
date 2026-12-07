"""Dízimo e oferta que vêm da recarga dos Vales (vale-alimentação etc.).

Cada Vale marcado com "Considerar no dízimo" / "Considerar na oferta" gera um
dízimo e uma oferta sobre a recarga vigente, pela mesma regra do salário
(``calculate_pay``: dízimo 10% e oferta sobre o restante, ambos para cima).
Valores em centavos inteiros, saindo como ``Decimal``.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from core.services.person_pay import calculate_pay


@dataclass(frozen=True)
class VoucherPayInput:
    """Um Vale como entrada do cálculo: rótulo, recarga e as duas marcas.

    Example:
        >>> VoucherPayInput("Swile - Alimentação", 10_000, True, True).label
        'Swile - Alimentação'
    """

    label: str
    recharge_centavos: int
    consider_in_tithe: bool
    consider_in_offering: bool


@dataclass(frozen=True)
class VoucherPayLine:
    """Dízimo e oferta de um Vale, em centavos inteiros.

    Example:
        >>> VoucherPayLine("Swile", Decimal("1000"), Decimal("450")).tithe
        Decimal('1000')
    """

    label: str
    tithe: Decimal
    offering: Decimal


def voucher_pay_line(
    voucher: VoucherPayInput,
    is_tither: bool,
    is_offerer: bool,
    offering_percent: int,
) -> VoucherPayLine:
    """Dízimo e oferta de um Vale, mesmo quando os dois dão zero.

    Example:
        >>> voucher_pay_line(VoucherPayInput("Swile", 10_000, False, False), True, True, 5)
        VoucherPayLine(label='Swile', tithe=Decimal('0'), offering=Decimal('0'))
    """
    # A marca do Vale só vale se a pessoa também tem o papel (dizimista/ofertante).
    pay = calculate_pay(
        voucher.recharge_centavos,
        0,
        is_tither and voucher.consider_in_tithe,
        is_offerer and voucher.consider_in_offering,
        offering_percent,
    )
    return VoucherPayLine(voucher.label, pay.tithe, pay.offering)


def voucher_pay_lines(
    vouchers: Iterable[VoucherPayInput],
    is_tither: bool,
    is_offerer: bool,
    offering_percent: int,
) -> list[VoucherPayLine]:
    """Uma linha por Vale que realmente gera dízimo ou oferta, na ordem dada.

    Vales sem nenhum valor a pagar (sem marca, ou sem o papel correspondente)
    ficam de fora.

    Example:
        >>> vale = VoucherPayInput("Swile", 10_000, True, True)
        >>> voucher_pay_lines([vale], True, True, 5)
        [VoucherPayLine(label='Swile', tithe=Decimal('1000'), offering=Decimal('450'))]
    """
    lines = (
        voucher_pay_line(voucher, is_tither, is_offerer, offering_percent)
        for voucher in vouchers
    )
    return [line for line in lines if line.tithe or line.offering]


def net_after_vouchers(net_salary: Decimal, lines: Iterable[VoucherPayLine]) -> Decimal:
    """Desconta do líquido o dízimo e a oferta de todos os Vales.

    Example:
        >>> net_after_vouchers(Decimal("100000"), [VoucherPayLine("A", Decimal("1000"), Decimal("450"))])
        Decimal('98550')
    """
    return net_salary - sum((line.tithe + line.offering for line in lines), Decimal(0))


def total_recharge(vouchers: Iterable[VoucherPayInput]) -> Decimal:
    """Soma a recarga de todos os Vales, com ou sem marca de dízimo/oferta.

    Example:
        >>> total_recharge([VoucherPayInput("Swile", 10_000, False, False)])
        Decimal('10000')
    """
    return sum((Decimal(v.recharge_centavos) for v in vouchers), Decimal(0))
