"""Tests for the Person domain entity and its role flags (Req 1.9).

A person carries two independent flags, ``can_own`` and ``can_be_debtor``,
replacing the former exclusive ``PersonType`` (person-roles feature).
"""

import dataclasses

import pytest

from core.domain.person import Person


def _make_person(**overrides: object) -> Person:
    fields: dict[str, object] = {
        "id": 1,
        "name": "Sueli",
        "can_own": True,
        "can_be_debtor": False,
        "gross_salary": 500_000,
        "salary_deductions": 0,
        "is_tither": True,
        "is_offerer": False,
        "offering_percent": 0,
        "active": True,
    }
    fields.update(overrides)
    return Person(**fields)  # type: ignore[arg-type]


def test_person_type_enum_no_longer_exists() -> None:
    import core.domain as domain
    import core.domain.person as person_module

    assert not hasattr(person_module, "PersonType")
    assert not hasattr(domain, "PersonType")


def test_person_can_hold_both_roles_at_once() -> None:
    person = _make_person(can_own=True, can_be_debtor=True)

    assert person.can_own is True
    assert person.can_be_debtor is True


def test_person_construction_keeps_fields() -> None:
    person = _make_person()

    assert person.id == 1
    assert person.name == "Sueli"
    assert person.can_own is True
    assert person.can_be_debtor is False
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
    assert _make_person() != _make_person(can_be_debtor=True)


def test_core_domain_exports_person() -> None:
    from core.domain import Person as ExportedPerson

    assert ExportedPerson is Person
