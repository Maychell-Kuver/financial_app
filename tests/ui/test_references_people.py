"""Person integration with the expense-form references (Requirement 7.1-7.4).

RED-phase tests for the people-aware ``ReferenceDataViewModel``:

- ``owners()``  -> active members only            (Req 7.1, 7.3)
- ``debtors()`` -> active debtors only             (Req 7.2, 7.3)
- ``all_people_lookup()`` -> id -> full name for every person, including
  inactive ones and both types                     (Req 7.4)
- ``main_window._build_ref_lookup`` exposes that full lookup as
  ``RefLookup.people`` so the installment list resolves inactive names (7.4).

Production symbols that do not exist yet (``add_person``, ``owners``,
``debtors``, ``all_people_lookup``, ``RefLookup.people``) are reached only at
call time, so every failure here is AttributeError/ImportError/assertion.

Properties: 15 (combo filters) and 16 (lookup includes inactive).
"""

from datetime import date

from hypothesis import HealthCheck, given
from hypothesis import strategies as st

from tests.pbt import pbt_settings
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Installment

from db.repositories import InstallmentRepository

from ui.dto import PersonRef
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_list import InstallmentListViewModel
from ui.viewmodels.references import ReferenceDataViewModel

from tests.ui.person_support import (
    reset_person_tables,
    seed_expense_for_person,
    seed_person,
)

_PBT_SETTINGS = pbt_settings(
    100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)

PersonSpec = tuple[str, bool]  # (type, active)

_person_specs = st.lists(
    st.tuples(st.sampled_from(["member", "debtor"]), st.booleans()),
    max_size=8,
)
_name_chars = st.characters(whitelist_categories=("Lu", "Ll"), max_codepoint=0x24F)


def _seed_specs(
    session_factory: sessionmaker[Session], specs: list[PersonSpec]
) -> list[tuple[int, str, str, bool]]:
    """Seed one person per spec (unique names); return (id, name, type, active)."""
    seeded = []
    for index, (kind, active) in enumerate(specs):
        name = f"Pessoa {index} {kind}"
        person_id = seed_person(session_factory, name, type=kind, active=active)
        seeded.append((person_id, name, kind, active))
    return seeded


def _read_vm(session_factory: sessionmaker[Session]) -> tuple[Session, ReferenceDataViewModel]:
    """Open a fresh read session (closed by the caller) and its viewmodel."""
    session = session_factory()
    return session, ReferenceDataViewModel(session)


# ---------------------------------------------------------------------------
# Examples: empty combos and filters (Req 7.1-7.3)
# ---------------------------------------------------------------------------


def test_owners_and_debtors_empty_without_people(
    session_factory: sessionmaker[Session],
) -> None:
    """No person at all -> both lists are [] (zero combo options)."""
    reset_person_tables(session_factory)
    session, vm = _read_vm(session_factory)
    try:
        assert vm.owners() == []
        assert vm.debtors() == []
    finally:
        session.close()


def test_only_debtors_leave_owners_empty(
    session_factory: sessionmaker[Session],
) -> None:
    """With only debtors registered, the owner list is empty."""
    reset_person_tables(session_factory)
    debtor_id = seed_person(session_factory, "Devedor Um", type="debtor")
    session, vm = _read_vm(session_factory)
    try:
        assert vm.owners() == []
        assert vm.debtors() == [PersonRef(id=debtor_id, name="Devedor Um")]
    finally:
        session.close()


def test_only_inactive_people_leave_both_lists_empty(
    session_factory: sessionmaker[Session],
) -> None:
    """Inactive members and debtors never appear in owners or debtors."""
    reset_person_tables(session_factory)
    seed_person(session_factory, "Membro Inativo", type="member", active=False)
    seed_person(session_factory, "Devedor Inativo", type="debtor", active=False)
    session, vm = _read_vm(session_factory)
    try:
        assert vm.owners() == []
        assert vm.debtors() == []
    finally:
        session.close()


def test_owners_exclude_debtors_and_inactive_members(
    session_factory: sessionmaker[Session],
) -> None:
    """owners() holds only the active member among mixed people."""
    reset_person_tables(session_factory)
    member_id = seed_person(session_factory, "Membro Ativo", type="member")
    seed_person(session_factory, "Membro Inativo", type="member", active=False)
    seed_person(session_factory, "Devedor Ativo", type="debtor")
    session, vm = _read_vm(session_factory)
    try:
        assert vm.owners() == [PersonRef(id=member_id, name="Membro Ativo")]
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Examples: full lookup (Req 7.4)
# ---------------------------------------------------------------------------


def test_all_people_lookup_empty_without_people(
    session_factory: sessionmaker[Session],
) -> None:
    """No person -> empty mapping, never None."""
    reset_person_tables(session_factory)
    session, vm = _read_vm(session_factory)
    try:
        assert vm.all_people_lookup() == {}
    finally:
        session.close()


def test_all_people_lookup_keeps_inactive_person_full_name(
    session_factory: sessionmaker[Session],
) -> None:
    """An inactive person keeps the complete, untruncated name in the lookup."""
    reset_person_tables(session_factory)
    long_name = "Maria das Graças Silva de Albuquerque e Souza Neto"
    person_id = seed_person(session_factory, long_name, active=False)
    session, vm = _read_vm(session_factory)
    try:
        assert vm.all_people_lookup()[person_id] == long_name
    finally:
        session.close()


def test_installment_list_lookup_resolves_inactive_owner_name(
    session_factory: sessionmaker[Session],
) -> None:
    """MainWindow's ref lookup resolves the inactive owner of a listed installment."""
    from ui.windows.main_window import _build_ref_lookup

    reset_person_tables(session_factory)
    owner_id = seed_person(session_factory, "Ana Inativa", active=False)
    expense_id = seed_expense_for_person(session_factory, owner_id, "Mercado")
    with unit_of_work(session_factory) as write_session:
        InstallmentRepository(write_session).add(
            Installment(
                expense_id=expense_id,
                number=1,
                amount=10_000,
                due_date=date(2026, 1, 10),
                reference_month=1,
                reference_year=2026,
            )
        )
    session = session_factory()
    try:
        refs = _build_ref_lookup(session)
        rows = InstallmentListViewModel(session, refs).rows_for_period(2026, 1)
        assert [row.name for row in rows] == ["Mercado"]
        assert refs.people[owner_id] == "Ana Inativa"
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Property 15
# ---------------------------------------------------------------------------


# Feature: person-registration, Property 15: Filtros dos combos de dono e devedor
# **Validates: Requirements 7.1, 7.2, 7.3**
@_PBT_SETTINGS
@given(specs=_person_specs)
def test_property_15_owner_and_debtor_filters(
    session_factory: sessionmaker[Session], specs: list[PersonSpec]
) -> None:
    """owners == active members; debtors == active debtors; no inactive anywhere."""
    reset_person_tables(session_factory)
    seeded = _seed_specs(session_factory, specs)
    expected_owners = {(i, n) for i, n, kind, act in seeded if kind == "member" and act}
    expected_debtors = {(i, n) for i, n, kind, act in seeded if kind == "debtor" and act}
    inactive_ids = {i for i, _n, _k, act in seeded if not act}
    session, vm = _read_vm(session_factory)
    try:
        owners, debtors = vm.owners(), vm.debtors()
    finally:
        session.close()
    assert {(p.id, p.name) for p in owners} == expected_owners
    assert {(p.id, p.name) for p in debtors} == expected_debtors
    assert not inactive_ids & {p.id for p in owners + debtors}


# ---------------------------------------------------------------------------
# Property 16
# ---------------------------------------------------------------------------


# Feature: person-registration, Property 16: Lookup de nomes inclui inativas
# **Validates: Requirements 7.4**
@_PBT_SETTINGS
@given(
    specs=_person_specs,
    suffix=st.text(alphabet=_name_chars, min_size=1, max_size=60),
)
def test_property_16_lookup_includes_inactive_full_names(
    session_factory: sessionmaker[Session], specs: list[PersonSpec], suffix: str
) -> None:
    """all_people_lookup maps every person id (any type, any state) to its full name."""
    reset_person_tables(session_factory)
    expected: dict[int, str] = {}
    for index, (kind, active) in enumerate(specs):
        name = f"{index}-{suffix}"
        expected[seed_person(session_factory, name, type=kind, active=active)] = name
    session, vm = _read_vm(session_factory)
    try:
        lookup = vm.all_people_lookup()
    finally:
        session.close()
    assert lookup == expected
