"""Mapper and domain tests for the installment competence month (task 4.1).

Covers Req 2.3 and 3.1: the domain Installment carries optional
reference_month/reference_year, and the mapper keeps them when present or
derives them from due_date when absent (non-credit rule).
"""

from datetime import date

from core.domain import Installment

from db import models
from db.repositories._mappers import installment_to_model, model_to_installment


def _installment(**overrides: object) -> Installment:
    fields: dict[str, object] = {
        "expense_id": 1,
        "number": 1,
        "amount": 10_000,
        "due_date": date(2026, 12, 11),
    }
    fields.update(overrides)
    return Installment(**fields)  # type: ignore[arg-type]


def test_installment_competence_defaults_to_none() -> None:
    installment = _installment()

    assert installment.reference_month is None
    assert installment.reference_year is None


def test_installment_accepts_competence_fields() -> None:
    installment = _installment(reference_month=11, reference_year=2026)

    assert (installment.reference_month, installment.reference_year) == (11, 2026)


def test_to_model_keeps_domain_competence_when_present() -> None:
    installment = _installment(reference_month=11, reference_year=2026)

    model = installment_to_model(installment)

    assert (model.reference_month, model.reference_year) == (11, 2026)
    assert model.due_date == "2026-12-11"


def test_to_model_derives_competence_from_due_date_when_none() -> None:
    installment = _installment(due_date=date(2027, 1, 5))

    model = installment_to_model(installment)

    assert (model.reference_month, model.reference_year) == (1, 2027)


def test_to_model_derives_only_missing_field_from_due_date() -> None:
    installment = _installment(reference_month=11, reference_year=None)

    model = installment_to_model(installment)

    assert model.reference_year is not None


def test_model_to_installment_fills_competence_fields() -> None:
    model = models.Installment(
        id=7,
        expense_id=1,
        number=2,
        amount=5_000,
        due_date="2026-12-11",
        reference_month=11,
        reference_year=2026,
    )

    installment = model_to_installment(model)

    assert (installment.reference_month, installment.reference_year) == (11, 2026)
    assert installment.due_date == date(2026, 12, 11)
    assert installment.id == 7


def test_round_trip_preserves_competence() -> None:
    original = _installment(reference_month=11, reference_year=2026)

    restored = model_to_installment(installment_to_model(original))

    assert (restored.reference_month, restored.reference_year) == (11, 2026)
