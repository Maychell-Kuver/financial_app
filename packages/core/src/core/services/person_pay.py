"""Cálculo de dízimo, oferta e salário líquido (Req 2).

Todos os valores monetários entram em centavos inteiros e saem como ``Decimal``
de centavos inteiros, sem float. Dízimo e oferta são arredondados para cima.
"""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class PersonPay:
    """Resultado do cálculo, em centavos inteiros."""

    tithe: Decimal
    offering: Decimal
    net_salary: Decimal


class InvalidPayInputError(ValueError):
    """Entrada inválida: a mensagem traz campo, valor recebido e esperado."""


def _reject(field: str, received: object, expected: str) -> InvalidPayInputError:
    return InvalidPayInputError(
        f"{field}: recebido {received!r}; esperado {expected}"
    )


def _check_int(field: str, value: object, minimum: int, maximum: int | None) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _reject(field, value, "inteiro")
    if value < minimum or (maximum is not None and value > maximum):
        bound = f"inteiro >= {minimum}" if maximum is None else (
            f"inteiro entre {minimum} e {maximum}"
        )
        raise _reject(field, value, bound)


def _validate(
    gross_salary: int,
    salary_deductions: int,
    is_tither: bool,
    is_offerer: bool,
    offering_percent: int,
) -> None:
    _check_int("gross_salary", gross_salary, 0, None)
    _check_int("salary_deductions", salary_deductions, 0, None)
    _check_int("offering_percent", offering_percent, 0, 100)
    for field, flag in (("is_tither", is_tither), ("is_offerer", is_offerer)):
        if not isinstance(flag, bool):
            raise _reject(field, flag, "bool")


def _ceil_div(numerator: int, denominator: int) -> int:
    """Divisão inteira arredondada para cima (sem float)."""
    return -(-numerator // denominator)


def calculate_pay(
    gross_salary: int,
    salary_deductions: int,
    is_tither: bool,
    is_offerer: bool,
    offering_percent: int,
) -> PersonPay:
    """Calcula dízimo, oferta e líquido em centavos inteiros.

    Dízimo e oferta são arredondados para cima ao centavo; a oferta incide sobre
    o bruto menos o dízimo já arredondado. O líquido é só soma/subtração.

    Exemplo: calculate_pay(500000, 50000, True, True, 10)
             -> PersonPay(Decimal("50000"), Decimal("45000"), Decimal("355000"))
    Arredondando: calculate_pay(484848, 48030, True, True, 5)
             -> PersonPay(Decimal("48485"), Decimal("21819"), Decimal("366514"))
    """
    _validate(gross_salary, salary_deductions, is_tither, is_offerer, offering_percent)
    tithe = _ceil_div(gross_salary, 10) if is_tither else 0
    base = gross_salary - tithe
    offering = _ceil_div(base * offering_percent, 100) if is_offerer else 0
    net = gross_salary - tithe - offering - salary_deductions
    return PersonPay(Decimal(tithe), Decimal(offering), Decimal(net))
