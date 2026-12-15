"""PersonRepository tests (TDD red phase) for the person-registration feature.

Legacy methods (`add`, `get`, `list_all`, `list_with_ids`) must keep their
signature and behavior (Req 1.10); the new methods are additive. Until the
production code exists these fail on the missing flags, methods or columns.
"""

from dataclasses import replace

import pytest
from hypothesis import HealthCheck, given
from hypothesis import strategies as st

from tests.pbt import pbt_settings
from sqlalchemy import text
from sqlalchemy.orm import Session

from core.domain import Person
from db.repositories import PersonRepository, RecordNotFoundError

EXPECTED_COLUMNS = {
    "id",
    "name",
    "can_own",
    "can_be_debtor",
    "can_be_creditor",
    "payment_info",
    "gross_salary",
    "salary_deductions",
    "is_tither",
    "is_offerer",
    "offering_percent",
    "active",
}


def _person(name: str = "Ana", **overrides: object) -> Person:
    values: dict[str, object] = dict(
        id=None,
        name=name,
        can_own=True,
        can_be_debtor=False,
        gross_salary=500_000,
        salary_deductions=50_000,
        is_tither=True,
        is_offerer=True,
        offering_percent=10,
        active=True,
    )
    values.update(overrides)
    return Person(**values)


def _columns(session: Session) -> set[str]:
    return {row[1] for row in session.execute(text("PRAGMA table_info(person)"))}


# --- legacy API unchanged (Req 1.10) ----------------------------------------


def test_legacy_add_creates_active_member_with_defaults(session: Session) -> None:
    repo = PersonRepository(session)
    person_id = repo.add("Sueli")
    assert repo.get_person(person_id) == Person(
        id=person_id,
        name="Sueli",
        can_own=True,
        can_be_debtor=False,
        gross_salary=0,
        salary_deductions=0,
        is_tither=False,
        is_offerer=False,
        offering_percent=0,
        active=True,
    )


def test_legacy_get_list_all_and_list_with_ids_still_work(session: Session) -> None:
    repo = PersonRepository(session)
    sueli = repo.add("Sueli")
    pai = repo.add_person(_person("Pai", can_own=False, can_be_debtor=True))
    assert repo.get(sueli) == "Sueli"
    assert repo.get(pai) == "Pai"
    assert repo.get(9999) is None
    assert sorted(repo.list_all()) == ["Pai", "Sueli"]
    assert sorted(repo.list_with_ids()) == sorted([(sueli, "Sueli"), (pai, "Pai")])


# --- add_person / get_person -------------------------------------------------


def test_add_person_returns_generated_id_and_get_person_reads_it(session: Session) -> None:
    repo = PersonRepository(session)
    person_id = repo.add_person(_person())
    assert isinstance(person_id, int)
    assert repo.get_person(person_id) == _person(id=person_id)


def test_get_person_returns_none_for_unknown_id(session: Session) -> None:
    assert PersonRepository(session).get_person(9999) is None


def test_person_table_stores_only_inputs_never_derived_values(session: Session) -> None:
    assert _columns(session) == EXPECTED_COLUMNS


# --- update_person -----------------------------------------------------------


def test_update_person_changes_every_editable_field(session: Session) -> None:
    repo = PersonRepository(session)
    person_id = repo.add_person(_person())
    changed = _person(
        "Ana Maria",
        id=person_id,
        can_own=False, can_be_debtor=True,
        gross_salary=123_456,
        salary_deductions=1_000,
        is_tither=False,
        is_offerer=False,
        offering_percent=0,
        active=False,
    )
    repo.update_person(changed)
    assert repo.get_person(person_id) == changed


def test_update_person_unknown_id_raises_not_found(session: Session) -> None:
    with pytest.raises(RecordNotFoundError):
        PersonRepository(session).update_person(_person(id=9999))


# --- list_people -------------------------------------------------------------


def test_list_people_returns_all_ordered_by_name_including_inactive(
    session: Session,
) -> None:
    repo = PersonRepository(session)
    repo.add_person(_person("Carlos"))
    repo.add_person(_person("Ana", active=False))
    repo.add_person(_person("Bia", can_own=False, can_be_debtor=True))
    assert [p.name for p in repo.list_people()] == ["Ana", "Bia", "Carlos"]


def test_list_people_empty_database_returns_empty_list(session: Session) -> None:
    assert PersonRepository(session).list_people() == []


# --- list_active_owners / list_active_debtors --------------------------------


def test_list_active_owners_and_debtors_filter_by_flag_and_active(
    session: Session,
) -> None:
    repo = PersonRepository(session)
    repo.add_person(_person("Membro Ativo"))
    repo.add_person(_person("Membro Inativo", active=False))
    repo.add_person(_person("Devedor Ativo", can_own=False, can_be_debtor=True))
    repo.add_person(
        _person("Devedor Inativo", can_own=False, can_be_debtor=True, active=False)
    )
    owners = repo.list_active_owners()
    debtors = repo.list_active_debtors()
    assert [p.name for p in owners] == ["Membro Ativo"]
    assert [p.name for p in debtors] == ["Devedor Ativo"]


def test_person_with_both_flags_appears_in_owners_and_debtors(
    session: Session,
) -> None:
    repo = PersonRepository(session)
    repo.add_person(_person("Esposa", can_own=True, can_be_debtor=True))
    repo.add_person(_person("Amigo", can_own=False, can_be_debtor=True))
    assert [p.name for p in repo.list_active_owners()] == ["Esposa"]
    assert [p.name for p in repo.list_active_debtors()] == ["Amigo", "Esposa"]


def test_list_active_owners_and_debtors_empty_when_nobody_matches(
    session: Session,
) -> None:
    repo = PersonRepository(session)
    assert repo.list_active_owners() == []
    assert repo.list_active_debtors() == []


def test_list_active_by_type_was_replaced(session: Session) -> None:
    assert not hasattr(PersonRepository(session), "list_active_by_type")


def test_add_person_without_any_role_raises_invalid_record(session: Session) -> None:
    from db.repositories import InvalidRecordValueError

    repo = PersonRepository(session)
    with pytest.raises(InvalidRecordValueError) as caught:
        repo.add_person(_person("Sem Papel", can_own=False, can_be_debtor=False))
    assert "roles" in str(caught.value)


def test_update_person_removing_every_role_raises_invalid_record(
    session: Session,
) -> None:
    from db.repositories import InvalidRecordValueError

    repo = PersonRepository(session)
    person_id = repo.add_person(_person())
    with pytest.raises(InvalidRecordValueError):
        repo.update_person(
            _person(id=person_id, can_own=False, can_be_debtor=False)
        )


# --- set_active --------------------------------------------------------------


def test_set_active_toggles_only_the_active_flag(session: Session) -> None:
    repo = PersonRepository(session)
    person_id = repo.add_person(_person())
    repo.set_active(person_id, False)
    assert repo.get_person(person_id) == _person(id=person_id, active=False)
    repo.set_active(person_id, True)
    assert repo.get_person(person_id) == _person(id=person_id, active=True)


def test_set_active_unknown_id_raises_not_found(session: Session) -> None:
    with pytest.raises(RecordNotFoundError):
        PersonRepository(session).set_active(9999, False)


# --- name_exists -------------------------------------------------------------


def test_name_exists_is_case_insensitive(session: Session) -> None:
    repo = PersonRepository(session)
    repo.add_person(_person("Ana"))
    assert repo.name_exists("ana") is True
    assert repo.name_exists("ANA") is True
    assert repo.name_exists("Bia") is False


def test_name_exists_ignores_the_excluded_id(session: Session) -> None:
    repo = PersonRepository(session)
    ana = repo.add_person(_person("Ana"))
    repo.add_person(_person("Bia"))
    assert repo.name_exists("ANA", exclude_id=ana) is False
    assert repo.name_exists("bia", exclude_id=ana) is True


# --- Property 8 --------------------------------------------------------------

_name = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
    min_size=1,
    max_size=100,
).filter(lambda value: value.strip() != "")


@st.composite
def valid_people(draw: st.DrawFn) -> Person:
    can_own, can_be_debtor = draw(
        st.sampled_from([(True, False), (False, True), (True, True)])
    )
    return Person(
        id=None,
        name=draw(_name),
        can_own=can_own,
        can_be_debtor=can_be_debtor,
        gross_salary=draw(st.integers(0, 10**9)),
        salary_deductions=draw(st.integers(0, 10**9)),
        is_tither=draw(st.booleans()),
        is_offerer=draw(st.booleans()),
        offering_percent=draw(st.integers(0, 100)),
        active=draw(st.booleans()),
    )


# Feature: person-registration, Property 8: Round-trip do repositório
# Validates: Requirements 1.9, 1.11
@pbt_settings(
    100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(person=valid_people())
def test_property_8_repository_round_trip(session: Session, person: Person) -> None:
    try:
        repo = PersonRepository(session)
        person_id = repo.add_person(person)
        assert repo.get_person(person_id) == replace(person, id=person_id)
        assert _columns(session) == EXPECTED_COLUMNS
    finally:
        session.rollback()
