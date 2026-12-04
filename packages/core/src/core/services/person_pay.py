"""Cálculo exato de dízimo, oferta e salário líquido (Req 2).

Todos os valores monetários entram em centavos inteiros e saem como ``Decimal``
exato, sem float e sem arredondamento.
"""

from dataclasses import dataclass
from decimal import Decimal, localcontext

# Precisão alta evita arredondamento implícito; /10 e /100 de inteiros são exatos.
_PRECISION = 50


@dataclass(frozen=True)
class PersonPay:
    """Resultado do cálculo, em centavos exatos."""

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


def calculate_pay(
    gross_salary: int,
    salary_deductions: int,
    is_tither: bool,
    is_offerer: bool,
    offering_percent: int,
) -> PersonPay:
    """Calcula dízimo, oferta e líquido sem arredondar.

    Exemplo: calculate_pay(500000, 50000, True, True, 10)
             -> PersonPay(Decimal("50000"), Decimal("45000"), Decimal("355000"))
    """
    _validate(gross_salary, salary_deductions, is_tither, is_offerer, offering_percent)
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        gross = Decimal(gross_salary)
        tithe = gross / 10 if is_tither else Decimal(0)
        offering = (gross - tithe) * offering_percent / 100 if is_offerer else Decimal(0)
        net = gross - tithe - offering - Decimal(salary_deductions)
    return PersonPay(tithe=tithe, offering=offering, net_salary=net)
