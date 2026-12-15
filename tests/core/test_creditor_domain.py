"""Creditor feature, core layer: Person/Expense fields, auto-payment, pay-in-full.

``Person.can_be_creditor`` / ``payment_info`` and ``Expense.creditor_id`` are
additive (defaults keep every existing constructor call valid). A
``person_debt`` installment is never paid automatically, and ``pay_in_full``
turns an open installment into one payment for its whole outstanding amount.
"""

from datetime import date

import pytest

from core.domain import Expense, Installment, Payment, Person
from core.services.auto_payment import is_auto_paid


def _person(**overrides: object) -> Person:
    fields: dict[str, object] = {
        "id": 1,
        "name": "Matheus",
        "can_own": False,
        "can_be_debtor": False,
        "gross_salary": 0,
        "salary_deductions": 0,
        "is_tither": False,
        "is_offerer": False,
        "offering_percent": 0,
        "active": True,
    }
    fields.update(overrides)
    return Person(**fields)  # type: ignore[arg-type]


def test_person_defaults_to_not_creditor_with_empty_payment_info() -> None:
    person = _person(can_own=True)

    assert person.can_be_creditor is False
    assert person.payment_info == ""


def test_person_keeps_creditor_flag_and_payment_info() -> None:
    person = _person(can_be_creditor=True, payment_info="Pix para CPF: 123")

    assert person.can_be_creditor is True
    assert person.payment_info == "Pix para CPF: 123"


def test_expense_creditor_id_defaults_to_none_and_can_be_set() -> None:
    kwargs = dict(
        name="Dívida", total_amount=30_000, ref_month=1, ref_year=2026,
        person_id=1, category_id=2, payment_method_id=3, total_installments=10,
    )

    assert Expense(**kwargs).creditor_id is None
    assert Expense(**kwargs, creditor_id=7).creditor_id == 7


@pytest.mark.parametrize("installments", [1, 5])
def test_person_debt_is_never_paid_automatically(installments: int) -> None:
    paid = is_auto_paid("person_debt", None, installments, (1, 2026), (1, 2026))

    assert paid is False


def test_unknown_type_error_lists_person_debt() -> None:
    with pytest.raises(ValueError, match="person_debt"):
        is_auto_paid("alien", None, 1, (1, 2026), (1, 2026))


def _installment(**overrides: object) -> Installment:
    fields: dict[str, object] = {
        "id": 5, "expense_id": 1, "number": 3, "amount": 30_000,
        "due_date": date(2026, 12, 11),
    }
    fields.update(overrides)
    return Installment(**fields)  # type: ignore[arg-type]


def test_pay_in_full_pays_the_whole_installment_on_the_given_date() -> None:
    from core.services.installment_payment import pay_in_full

    payment = pay_in_full(_installment(), total_paid=0, paid_on=date(2026, 12, 10))

    assert payment == Payment(installment_id=5, date=date(2026, 12, 10), amount=30_000)


def test_pay_in_full_pays_only_the_outstanding_balance() -> None:
    from core.services.installment_payment import pay_in_full

    payment = pay_in_full(_installment(), total_paid=10_000, paid_on=date(2026, 12, 10))

    assert payment.amount == 20_000


def test_pay_in_full_rejects_an_already_paid_installment_naming_the_values() -> None:
    from core.services.installment_payment import AlreadyPaidError, pay_in_full

    with pytest.raises(AlreadyPaidError, match="30000"):
        pay_in_full(_installment(), total_paid=30_000, paid_on=date(2026, 12, 10))


def test_pay_in_full_rejects_an_installment_without_id() -> None:
    from core.services.installment_payment import pay_in_full

    with pytest.raises(ValueError, match="id"):
        pay_in_full(_installment(id=None), total_paid=0, paid_on=date(2026, 12, 10))
