"""Tests for the Person domain entity and PersonType enum (Req 1.9)."""

import dataclasses

import pytest

from core.domain.person import Person, PersonType


def _make_person(**overrides: object) -> Person:
    fields: dict[str, object] = {
        "id": 1,
        "name": "Sueli",
        "type": PersonType.MEMBER,
        "gross_salary": 500_000,
        "salary_deductions": 0,
        "is_tither": True,
        "is_offerer": False,
        "offering_percent": 0,
        "active": True,
    }
    fields.update(overrides)
    return Person(**fields)  # type: ignore[arg-type]


def test_person_type_values() -> None:
    assert PersonType.MEMBER.value == "member"
    assert PersonType.DEBTOR.value == "debtor"
    assert PersonType("member") is PersonType.MEMBER
    assert PersonType("debtor") is PersonType.DEBTOR


def test_person_type_is_str_enum() -> None:
    assert isinstance(PersonType.MEMBER, str)
    assert PersonType.DEBTOR == "debtor"


def test_person_type_rejects_unknown_value() -> None:
    with pytest.raises(ValueError):
        PersonType("admin")


def test_person_construction_keeps_fields() -> None:
    person = _make_person()

    assert person.id == 1
    assert person.name == "Sueli"
    assert person.type is PersonType.MEMBER
    assert person.gross_salary == 500_000
    assert person.salary_deductions == 0
    assert person.is_tither is True
    assert person.is_offerer is False
    assert person.offering_percent == 0
    assert person.active is True


def test_person_allows_unsaved_id_none() -> None:
    assert _make_person(id=None).id is None


def test_person_is_frozen() -> None:
    person = _make_person()

    with pytest.raises(dataclasses.FrozenInstanceError):
        person.name = "Outra"  # type: ignore[misc]


def test_person_equality_by_value() -> None:
    assert _make_person() == _make_person()
    assert _make_person() != _make_person(active=False)


def test_core_domain_exports_person() -> None:
    from core.domain import Person as ExportedPerson
    from core.domain import PersonType as ExportedPersonType

    assert ExportedPerson is Person
    assert ExportedPersonType is PersonType
