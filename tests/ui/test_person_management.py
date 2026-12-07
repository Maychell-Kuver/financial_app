"""Tests for PersonManagementViewModel against a real migrated SQLite.

RED phase of person-registration task 1.5: ``ui.viewmodels.person_management``,
the new DTOs and ``core.domain.Person`` do not exist yet, so collection fails
with ImportError. Covers create/update/deactivate/reactivate, rollback, absence
of a delete method and Properties 13 and 14.
"""

import dataclasses
import string

import pytest
from hypothesis import HealthCheck, given
from hypothesis import strategies as st

from tests.pbt import pbt_settings
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Person
from core.services.person_pay import calculate_pay
from db.repositories import PersonRepository
from tests.ui.person_support import (
    InducedFailure,
    make_form_values,
    reset_person_tables,
    seed_expense_for_person,
    seed_person,
    take_person_snapshot,
)
from ui.dto import PersonOperationResult, PersonRow
from ui.formatting import exact_centavos_to_reais_str, reais_str_to_centavos
from ui.unit_of_work import unit_of_work
from ui.viewmodels.person_management import PersonManagementViewModel

SessionFactory = sessionmaker[Session]

PROPERTY_SETTINGS = pbt_settings(
    100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)


@pytest.fixture
def vm(session_factory: SessionFactory) -> PersonManagementViewModel:
    reset_person_tables(session_factory)
    return PersonManagementViewModel(session_factory)


def _load(session_factory: SessionFactory, person_id: int) -> Person | None:
    with unit_of_work(session_factory) as session:
        return PersonRepository(session).get_person(person_id)


def _load_all(session_factory: SessionFactory) -> list[Person]:
    with unit_of_work(session_factory) as session:
        return sorted(PersonRepository(session).list_people(), key=lambda p: p.id or 0)


# ---------------------------------------------------------------- create


def test_create_persists_person_with_all_fields(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    values = make_form_values(
        "  Sueli ", "member", "5.000,00", "500,00", True, True, "10"
    )

    result = vm.create(values)

    assert isinstance(result, PersonOperationResult)
    assert result.ok is True and result.person_id is not None
    assert result.errors == ()
    saved = _load(session_factory, result.person_id)
    assert saved == Person(
        id=result.person_id,
        name="Sueli",
        can_own=True,
        can_be_debtor=False,
        gross_salary=500_000,
        salary_deductions=50_000,
        is_tither=True,
        is_offerer=True,
        offering_percent=10,
        active=True,
    )


def test_create_persists_person_with_both_roles(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    result = vm.create(make_form_values("Esposa", "both"))

    assert result.ok is True and result.person_id is not None
    saved = _load(session_factory, result.person_id)
    assert saved is not None
    assert (saved.can_own, saved.can_be_debtor) == (True, True)
    [row] = vm.list_rows()
    assert row.type_label == "Membro e Devedor"


def test_create_duplicate_name_is_rejected_and_nothing_changes(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    seed_person(session_factory, "Ana")
    before = take_person_snapshot(session_factory)

    result = vm.create(make_form_values(" ANA "))

    assert result.ok is False and result.person_id is None
    assert result.errors and any("ANA" in e.message for e in result.errors)
    assert take_person_snapshot(session_factory) == before


# ---------------------------------------------------------------- update


def test_update_changes_the_person_and_keeps_active_flag(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = seed_person(session_factory, "Ana", active=False)

    result = vm.update(
        person_id, make_form_values("Ana Maria", "debtor", "1.000,00", "100,00")
    )

    assert result.ok is True and result.person_id == person_id
    saved = _load(session_factory, person_id)
    assert saved is not None
    assert (saved.name, saved.can_own, saved.can_be_debtor) == ("Ana Maria", False, True)
    assert (saved.gross_salary, saved.salary_deductions) == (100_000, 10_000)
    assert saved.active is False


def test_update_keeping_own_name_with_other_case_is_accepted(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = seed_person(session_factory, "ana")

    result = vm.update(person_id, make_form_values("ANA"))

    assert result.ok is True
    assert _load(session_factory, person_id).name == "ANA"  # type: ignore[union-attr]


def test_update_invalid_form_leaves_database_untouched(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = seed_person(session_factory, "Ana")
    before = take_person_snapshot(session_factory)

    result = vm.update(person_id, make_form_values("", gross_salary_text="abc"))

    assert result.ok is False and result.errors
    assert take_person_snapshot(session_factory) == before


def test_update_unknown_id_reports_the_id(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    seed_person(session_factory, "Ana")
    before = take_person_snapshot(session_factory)

    result = vm.update(9999, make_form_values("Outra"))

    assert result.ok is False
    assert result.message is not None and "9999" in result.message
    assert take_person_snapshot(session_factory) == before


def test_get_form_values_round_trips_stored_data(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = seed_person(
        session_factory, "Ana", "debtor", 123_456, 6_000, True, True, 25
    )

    values = vm.get_form_values(person_id)

    assert (values.name, values.can_own, values.can_be_debtor) == ("Ana", False, True)
    assert reais_str_to_centavos(values.gross_salary_text) == 123_456
    assert reais_str_to_centavos(values.salary_deductions_text) == 6_000
    assert (values.is_tither, values.is_offerer) == (True, True)
    assert values.offering_percent_text.strip() == "25"


# ------------------------------------------------- deactivate / reactivate


def test_deactivate_then_reactivate_toggles_only_active(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = seed_person(session_factory, "Ana", "debtor", 1_000, 10, True)
    original = _load(session_factory, person_id)
    assert original is not None

    off = vm.deactivate(person_id)

    assert off.ok is True and off.person_id == person_id
    assert _load(session_factory, person_id) == dataclasses.replace(
        original, active=False
    )
    on = vm.reactivate(person_id)
    assert on.ok is True
    assert _load(session_factory, person_id) == original


@pytest.mark.parametrize("operation", ["deactivate", "reactivate"])
def test_unknown_id_in_deactivate_and_reactivate_reports_the_id(
    vm: PersonManagementViewModel, session_factory: SessionFactory, operation: str
) -> None:
    seed_person(session_factory, "Ana")
    before = take_person_snapshot(session_factory)

    result = getattr(vm, operation)(4242)

    assert result.ok is False
    assert result.message is not None and "4242" in result.message
    assert take_person_snapshot(session_factory) == before


# -------------------------------------------------------------- rollback


def test_create_failure_rolls_back_and_reports_ptbr_message(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    before = take_person_snapshot(session_factory)

    with InducedFailure(session_factory, "INSERT", "person"):
        result = vm.create(make_form_values("Nova"))

    assert result.ok is False and result.message
    assert take_person_snapshot(session_factory) == before


def test_deactivate_failure_keeps_previous_status(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = seed_person(session_factory, "Ana")
    before = take_person_snapshot(session_factory)

    with InducedFailure(session_factory, "UPDATE", "person"):
        result = vm.deactivate(person_id)

    assert result.ok is False and result.message
    assert take_person_snapshot(session_factory) == before


def test_reactivate_failure_keeps_previous_status(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = seed_person(session_factory, "Ana", active=False)
    before = take_person_snapshot(session_factory)

    with InducedFailure(session_factory, "UPDATE", "person"):
        result = vm.reactivate(person_id)

    assert result.ok is False and result.message
    assert take_person_snapshot(session_factory) == before


# ------------------------------------------------------- no delete (6.11)


@pytest.mark.parametrize("name", ["delete", "remove", "delete_person", "destroy"])
def test_viewmodel_has_no_delete_operation(
    vm: PersonManagementViewModel, name: str
) -> None:
    assert not hasattr(vm, name)


# -------------------------------------------------------------- list_rows


def test_list_rows_empty(vm: PersonManagementViewModel) -> None:
    assert vm.list_rows() == []


def test_list_rows_example_with_exact_net_salary(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = seed_person(
        session_factory, "Ana", "member", 500_000, 50_000, True, True, 10
    )

    [row] = vm.list_rows()

    assert row == PersonRow(
        id=person_id,
        name="Ana",
        type_label="Membro",
        status_label="Ativa",
        net_salary_text="R$ 3.550,00",
        active=True,
        tithe_total_text="R$ 500,00",
        offering_total_text="R$ 450,00",
    )


def test_list_rows_net_salary_is_rounded_to_two_decimals(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    seed_person(session_factory, "Maychell", "member", 484_848, 48_030, True, True, 5)

    [row] = vm.list_rows()

    assert row.net_salary_text == "R$ 3.665,14"


_EXPECTED_LABELS = {"member": "Membro", "debtor": "Devedor", "both": "Membro e Devedor"}


# --- Strategies (properties 13 and 14) ----------------------------------------

_NAME_ALPHABET = string.ascii_letters + string.digits
person_specs = st.builds(
    lambda name, kind, gross, ded_part, tither, offerer, pct, active: dict(
        name=name,
        type=kind,
        gross_salary=gross,
        salary_deductions=min(ded_part, gross),
        is_tither=tither,
        is_offerer=offerer,
        offering_percent=pct,
        active=active,
    ),
    st.text(_NAME_ALPHABET, min_size=1, max_size=20),
    st.sampled_from(["member", "debtor", "both"]),
    st.integers(min_value=0, max_value=10_000_000),
    st.integers(min_value=0, max_value=10_000_000),
    st.booleans(),
    st.booleans(),
    st.integers(min_value=0, max_value=100),
    st.booleans(),
)


def _unique_names(specs: list[dict[str, object]]) -> bool:
    names = [str(spec["name"]).casefold() for spec in specs]
    return len(names) == len(set(names))


people_sets = st.lists(person_specs, min_size=0, max_size=8).filter(_unique_names)


# Feature: person-registration, Property 13: Linhas da lista refletem as pessoas
# **Validates: Requirements 6.3**
@PROPERTY_SETTINGS
@given(specs=people_sets)
def test_list_rows_reflect_every_person(
    session_factory: SessionFactory, specs: list[dict[str, object]]
) -> None:
    reset_person_tables(session_factory)
    ids = [seed_person(session_factory, **spec) for spec in specs]  # type: ignore[arg-type]

    rows = PersonManagementViewModel(session_factory).list_rows()

    assert len(rows) == len(specs)
    by_id = {row.id: row for row in rows}
    assert set(by_id) == set(ids)
    for person_id, spec in zip(ids, specs):
        net = calculate_pay(
            spec["gross_salary"],  # type: ignore[arg-type]
            spec["salary_deductions"],  # type: ignore[arg-type]
            spec["is_tither"],  # type: ignore[arg-type]
            spec["is_offerer"],  # type: ignore[arg-type]
            spec["offering_percent"],  # type: ignore[arg-type]
        ).net_salary
        row = by_id[person_id]
        assert row.name == spec["name"]
        assert row.type_label == _EXPECTED_LABELS[spec["type"]]  # type: ignore[index]
        assert row.status_label == ("Ativa" if spec["active"] else "Inativa")
        assert row.active is spec["active"]
        assert row.net_salary_text == exact_centavos_to_reais_str(net)


@st.composite
def deactivation_cases(
    draw: st.DrawFn,
) -> tuple[list[dict[str, object]], int, list[tuple[int, int | None]]]:
    """(people, index of the active target, expenses as (owner_idx, debtor_idx))."""
    specs = draw(people_sets.filter(lambda s: len(s) >= 1))
    index = draw(st.integers(min_value=0, max_value=len(specs) - 1))
    specs[index] = {**specs[index], "active": True}
    position = st.integers(min_value=0, max_value=len(specs) - 1)
    expenses = draw(
        st.lists(st.tuples(position, st.none() | position), min_size=0, max_size=5)
    )
    return specs, index, expenses


# Feature: person-registration, Property 14: Desativação não altera gastos
# **Validates: Requirements 6.8, 6.9, 7.5**
@PROPERTY_SETTINGS
@given(case=deactivation_cases())
def test_deactivation_changes_only_active_and_reactivation_restores(
    session_factory: SessionFactory,
    case: tuple[list[dict[str, object]], int, list[tuple[int, int | None]]],
) -> None:
    reset_person_tables(session_factory)
    specs, index, expenses = case
    ids = [seed_person(session_factory, **spec) for spec in specs]  # type: ignore[arg-type]
    for number, (owner, debtor) in enumerate(expenses):
        seed_expense_for_person(
            session_factory,
            ids[owner],
            f"Gasto {number}",
            None if debtor is None else ids[debtor],
        )
    vm = PersonManagementViewModel(session_factory)
    people_before = _load_all(session_factory)
    snapshot_before = take_person_snapshot(session_factory)
    target_id = ids[index]

    assert vm.deactivate(target_id).ok is True

    expected = [
        dataclasses.replace(p, active=False) if p.id == target_id else p
        for p in people_before
    ]
    assert _load_all(session_factory) == expected
    snapshot_off = take_person_snapshot(session_factory)
    assert snapshot_off.expense_rows == snapshot_before.expense_rows
    assert snapshot_off.installment_rows == snapshot_before.installment_rows
    assert len(snapshot_off.expense_rows) == len(expenses)

    assert vm.reactivate(target_id).ok is True
    assert _load_all(session_factory) == people_before
    assert take_person_snapshot(session_factory) == snapshot_before
