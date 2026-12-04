"""Tests for core.services.person_pay (Req 2) with Hypothesis properties 1-4."""

import math
from decimal import Decimal
from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from core.services.person_pay import InvalidPayInputError, PersonPay, calculate_pay

_gross = st.integers(min_value=0, max_value=10**12)
_deductions = st.integers(min_value=0, max_value=10**12)
_percent = st.integers(min_value=0, max_value=100)
_flag = st.booleans()


# ---------------------------------------------------------------------------
# Examples (Req 2.6, 2.7)
# ---------------------------------------------------------------------------


def test_example_tithe_is_rounded_up_to_the_centavo() -> None:
    # R$ 1.234,56 -> dizimo R$ 123,456 -> arredondado para cima: R$ 123,46
    # (contrato novo, pedido pelo usuário: antes era a fração exata 12345.6)
    pay = calculate_pay(123_456, 0, True, False, 0)

    assert pay.tithe == Decimal("12346")
    assert pay.offering == Decimal("0")


def test_example_user_salary_rounds_tithe_and_offering_up() -> None:
    # Bruto 4.848,48; descontos 480,30; dizimista; ofertante 5%.
    pay = calculate_pay(484_848, 48_030, True, True, 5)

    assert pay == PersonPay(Decimal("48485"), Decimal("21819"), Decimal("366514"))


def test_exact_division_is_not_rounded_up() -> None:
    pay = calculate_pay(500_000, 0, True, True, 10)

    assert pay.tithe == Decimal("50000")
    assert pay.offering == Decimal("45000")


def test_zero_percent_and_zero_gross_give_zero() -> None:
    assert calculate_pay(0, 0, True, True, 50) == PersonPay(
        Decimal("0"), Decimal("0"), Decimal("0")
    )
    assert calculate_pay(999, 0, False, True, 0).offering == Decimal("0")


def test_offering_without_tithe_is_rounded_up() -> None:
    # 1001 * 5% = 50.05 centavos -> 51
    pay = calculate_pay(1001, 0, False, True, 5)

    assert pay.tithe == Decimal("0")
    assert pay.offering == Decimal("51")
    assert pay.net_salary == Decimal("950")


def test_example_full_pay() -> None:
    pay = calculate_pay(500_000, 50_000, True, True, 10)

    assert pay == PersonPay(Decimal("50000"), Decimal("45000"), Decimal("355000"))


def test_example_no_tithe_no_offering() -> None:
    pay = calculate_pay(100_000, 20_000, False, False, 50)

    assert pay.tithe == Decimal("0")
    assert pay.offering == Decimal("0")
    assert pay.net_salary == Decimal("80000")


def test_pay_is_frozen_dataclass_of_decimals() -> None:
    pay = calculate_pay(1000, 0, True, True, 10)

    assert all(isinstance(v, Decimal) for v in (pay.tithe, pay.offering, pay.net_salary))
    with pytest.raises(Exception):
        pay.tithe = Decimal("1")  # type: ignore[misc]


def test_invalid_pay_input_error_is_value_error() -> None:
    assert issubclass(InvalidPayInputError, ValueError)


@pytest.mark.parametrize(
    ("kwargs", "field", "received"),
    [
        ({"gross_salary": -1}, "gross_salary", "-1"),
        ({"salary_deductions": -5}, "salary_deductions", "-5"),
        ({"offering_percent": 101}, "offering_percent", "101"),
        ({"offering_percent": -1}, "offering_percent", "-1"),
    ],
)
def test_invalid_examples_raise_with_field_and_value(
    kwargs: dict[str, int], field: str, received: str
) -> None:
    args: dict[str, object] = {
        "gross_salary": 1000,
        "salary_deductions": 0,
        "is_tither": True,
        "is_offerer": True,
        "offering_percent": 10,
    }
    args.update(kwargs)

    with pytest.raises(InvalidPayInputError) as exc:
        calculate_pay(**args)  # type: ignore[arg-type]

    assert field in str(exc.value)
    assert received in str(exc.value)


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------


# Feature: person-registration, Property 1: Fórmulas exatas de pagamento
@settings(max_examples=100)
@given(
    gross=_gross,
    deductions=_deductions,
    is_tither=_flag,
    is_offerer=_flag,
    percent=_percent,
)
def test_property_1_exact_payment_formulas(
    gross: int, deductions: int, is_tither: bool, is_offerer: bool, percent: int
) -> None:
    """**Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.8**"""
    pay = calculate_pay(gross, deductions, is_tither, is_offerer, percent)

    # Contrato novo: dízimo e oferta sempre arredondados para cima em centavos.
    exact_tithe = Fraction(gross, 10) if is_tither else Fraction(0)
    expected_tithe = Fraction(math.ceil(exact_tithe))
    exact_offering = (
        (Fraction(gross) - expected_tithe) * percent / 100 if is_offerer else Fraction(0)
    )
    expected_offering = Fraction(math.ceil(exact_offering))
    assert isinstance(pay.tithe, Decimal)
    assert isinstance(pay.offering, Decimal)
    assert Fraction(pay.tithe) == expected_tithe
    assert Fraction(pay.offering) == expected_offering
    assert pay.tithe == pay.tithe.to_integral_value()
    assert pay.offering == pay.offering.to_integral_value()
    assert pay.net_salary == pay.net_salary.to_integral_value()


# Feature: person-registration, Property 2: Invariante do salário líquido
@settings(max_examples=100)
@given(
    gross=_gross,
    deductions=_deductions,
    is_tither=_flag,
    is_offerer=_flag,
    percent=_percent,
)
def test_property_2_net_salary_invariant(
    gross: int, deductions: int, is_tither: bool, is_offerer: bool, percent: int
) -> None:
    """**Validates: Requirements 2.5, 2.10**"""
    pay = calculate_pay(gross, deductions, is_tither, is_offerer, percent)

    expected_net = Fraction(gross) - Fraction(pay.tithe) - Fraction(pay.offering) - deductions
    assert isinstance(pay.net_salary, Decimal)
    assert Fraction(pay.net_salary) == expected_net


# Feature: person-registration, Property 3: Idempotência do cálculo
@settings(max_examples=100)
@given(
    gross=_gross,
    deductions=_deductions,
    is_tither=_flag,
    is_offerer=_flag,
    percent=_percent,
)
def test_property_3_calculation_is_idempotent(
    gross: int, deductions: int, is_tither: bool, is_offerer: bool, percent: int
) -> None:
    """**Validates: Requirements 2.11**"""
    first = calculate_pay(gross, deductions, is_tither, is_offerer, percent)
    second = calculate_pay(gross, deductions, is_tither, is_offerer, percent)

    assert first == second


_invalid_inputs = st.one_of(
    st.tuples(
        st.just("gross_salary"),
        st.integers(max_value=-1, min_value=-(10**12)),
        _deductions,
        _percent,
    ),
    st.tuples(
        st.just("salary_deductions"),
        _gross,
        st.integers(max_value=-1, min_value=-(10**12)),
        _percent,
    ),
    st.tuples(
        st.just("offering_percent"),
        _gross,
        _deductions,
        st.one_of(st.integers(max_value=-1), st.integers(min_value=101)),
    ),
)


# Feature: person-registration, Property 4: Entradas inválidas do cálculo são rejeitadas
@settings(max_examples=100)
@given(case=_invalid_inputs, is_tither=_flag, is_offerer=_flag)
def test_property_4_invalid_inputs_are_rejected(
    case: tuple[str, int, int, int], is_tither: bool, is_offerer: bool
) -> None:
    """**Validates: Requirements 2.9**"""
    field, gross, deductions, percent = case
    received = {
        "gross_salary": gross,
        "salary_deductions": deductions,
        "offering_percent": percent,
    }[field]

    with pytest.raises(InvalidPayInputError) as exc:
        calculate_pay(gross, deductions, is_tither, is_offerer, percent)

    assert field in str(exc.value)
    assert str(received) in str(exc.value)
