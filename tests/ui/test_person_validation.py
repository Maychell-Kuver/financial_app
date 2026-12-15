"""Tests for ``validate_person_form`` (person-registration, tasks 1.5).

RED phase: ``ui.viewmodels.person_validation``, ``ui.dto.PersonFormValues`` and
``core.domain.PersonType`` do not exist yet, so collection fails with
ImportError. Covers Properties 11 and 12 plus the Req 4.10 example.
"""

import string

import pytest
from hypothesis import HealthCheck, given
from hypothesis import strategies as st

from tests.pbt import pbt_settings
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import (
    make_form_values,
    reset_person_tables,
    seed_person,
    take_person_snapshot,
)
from ui.dto import PersonFormValues
from ui.viewmodels.person_management import PersonManagementViewModel
from ui.viewmodels.person_validation import validate_person_form

SessionFactory = sessionmaker[Session]

PROPERTY_SETTINGS = pbt_settings(
    100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)

# --- Strategies ---------------------------------------------------------------

# Letters and spaces only: no digits or hyphen, so BASE_NAME below never collides.
_NAME_ALPHABET = string.ascii_letters + "áéíóúç"
existing_names = st.lists(
    st.text(_NAME_ALPHABET, min_size=1, max_size=30).filter(lambda s: s.strip() == s),
    min_size=1,
    max_size=6,
).filter(lambda names: len({n.casefold() for n in names}) == len(names))

BASE_NAME = "Base-123"
_padding = st.text(alphabet=" \t", min_size=0, max_size=4)
_case_changes = st.sampled_from([str.swapcase, str.upper, str.lower, lambda s: s])


def _valid(**changes: object) -> PersonFormValues:
    """A valid form (Membro, R$ 1.000,00 bruto, sem descontos) with overrides."""
    base = dict(name=BASE_NAME, gross_salary_text="1000,00")
    return make_form_values(**{**base, **changes})  # type: ignore[arg-type,return-value]


@st.composite
def invalid_cases(
    draw: st.DrawFn, names: list[str]
) -> tuple[PersonFormValues, str | None]:
    """(invalid form, text that must appear in the messages or None).

    One defect per case, covering Req 4.1-4.8. The expected text is the
    received value (or the limit) the message must quote.
    """
    kind = draw(
        st.sampled_from(
            ["empty", "long", "duplicate", "money", "percent", "discount", "net", "roles"]
        )
    )
    if kind == "empty":
        raw = draw(st.sampled_from(["", " ", "   ", "\t"]))
        return _valid(name=raw), None
    if kind == "long":
        size = draw(st.integers(min_value=101, max_value=160))
        return _valid(name=draw(_padding) + "x" * size + draw(_padding)), "100"
    if kind == "duplicate":
        original = draw(st.sampled_from(names))
        typed = draw(_padding) + draw(_case_changes)(original) + draw(_padding)
        return _valid(name=typed), typed.strip()
    if kind == "money":
        raw = draw(st.sampled_from(["", "abc", "-10,00", "1,234", "12,3,4", "1x"]))
        field = draw(st.sampled_from(["gross_salary_text", "salary_deductions_text"]))
        return _valid(**{field: raw}), raw or None
    if kind == "percent":
        raw = draw(st.sampled_from(["101", "-1", "1000", "abc", "10.5", ""]))
        return _valid(is_offerer=True, offering_percent_text=raw), raw or None
    if kind == "roles":
        return _valid(can_own=False, can_be_debtor=False), "Membro"
    if kind == "discount":
        return _valid(salary_deductions_text="1000,01"), None
    # net < 0: tithe 10% + offering 90% of the rest leaves exactly -deductions.
    return (
        _valid(
            is_tither=True,
            is_offerer=True,
            offering_percent_text="100",
            salary_deductions_text="0,01",
        ),
        None,
    )


# Feature: person-registration, Property 11: Entradas inválidas do formulário são rejeitadas sem alterar dados
# **Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8**
@PROPERTY_SETTINGS
@given(data=st.data(), names=existing_names)
def test_invalid_form_is_rejected_without_changing_data(
    session_factory: SessionFactory, data: st.DataObject, names: list[str]
) -> None:
    reset_person_tables(session_factory)
    existing = [(seed_person(session_factory, n), n) for n in names]
    values, quoted = data.draw(invalid_cases([n for _, n in existing]))
    before = take_person_snapshot(session_factory)

    person, errors = validate_person_form(values, existing, None)

    assert person is None
    assert errors
    if quoted:
        assert any(quoted in error.message for error in errors)
    result = PersonManagementViewModel(session_factory).create(values)
    assert result.ok is False and result.errors
    assert take_person_snapshot(session_factory) == before


# Feature: person-registration, Property 12: Edição do próprio nome é aceita
# **Validates: Requirements 4.9**
@PROPERTY_SETTINGS
@given(data=st.data(), names=existing_names)
def test_editing_own_name_or_its_case_is_accepted(
    data: st.DataObject, names: list[str]
) -> None:
    existing = list(enumerate(names, start=1))
    editing_id, original = data.draw(st.sampled_from(existing))
    typed = data.draw(_padding) + data.draw(_case_changes)(original) + data.draw(_padding)

    person, errors = validate_person_form(_valid(name=typed), existing, editing_id)

    assert errors == []
    assert person is not None and person.id == editing_id
    assert person.name.casefold() == original.casefold()


# --- Examples -----------------------------------------------------------------


def test_debtor_tither_and_offerer_values_are_kept_as_typed() -> None:
    """Req 4.10: Devedor may be dizimista/ofertante; values stored as informed."""
    values = make_form_values(
        name=" Devedor Um ",
        type="debtor",
        gross_salary_text="5.000,00",
        salary_deductions_text="500,00",
        is_tither=True,
        is_offerer=True,
        offering_percent_text="10",
    )

    person, errors = validate_person_form(values, [], None)

    assert errors == [] and person is not None
    assert (person.can_own, person.can_be_debtor) == (False, True)
    assert (person.gross_salary, person.salary_deductions) == (500_000, 50_000)
    assert (person.is_tither, person.is_offerer, person.offering_percent) == (
        True,
        True,
        10,
    )
    assert person.name == "Devedor Um" and person.id is None


@pytest.mark.parametrize("percent", ["0", "100"])
def test_percent_boundaries_are_accepted(percent: str) -> None:
    values = _valid(is_offerer=True, offering_percent_text=percent)

    person, errors = validate_person_form(values, [], None)

    assert errors == [] and person is not None
    assert person.offering_percent == int(percent)


def test_name_of_exactly_100_characters_is_accepted() -> None:
    person, errors = validate_person_form(_valid(name="x" * 100), [], None)

    assert errors == [] and person is not None


def test_discount_equal_to_gross_is_accepted() -> None:
    person, errors = validate_person_form(
        _valid(salary_deductions_text="1000,00"), [], None
    )

    assert errors == [] and person is not None



def test_person_without_any_role_is_rejected_naming_both_roles() -> None:
    values = _valid(can_own=False, can_be_debtor=False)

    person, errors = validate_person_form(values, [], None)

    assert person is None
    assert [e.message for e in errors] == ["Selecione ao menos um papel: Membro, Devedor ou Credor."]


@pytest.mark.parametrize("roles", [(True, False), (False, True), (True, True)])
def test_each_role_combination_with_at_least_one_flag_is_accepted(
    roles: tuple[bool, bool],
) -> None:
    values = _valid(can_own=roles[0], can_be_debtor=roles[1])

    person, errors = validate_person_form(values, [], None)

    assert errors == [] and person is not None
    assert (person.can_own, person.can_be_debtor) == roles
