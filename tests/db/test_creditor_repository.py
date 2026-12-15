"""Creditor feature, db layer: person roles, expense.creditor_id, open installments."""

from dataclasses import replace
from datetime import date

import pytest
from sqlalchemy.orm import Session

from core.domain import Expense, Installment, Payment, Person
from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    InvalidRecordValueError,
    PaymentMethodRepository,
    PaymentRepository,
    PersonRepository,
)


def _person(name: str, **overrides: object) -> Person:
    values: dict[str, object] = dict(
        id=None, name=name, can_own=False, can_be_debtor=False,
        gross_salary=0, salary_deductions=0, is_tither=False,
        is_offerer=False, offering_percent=0, active=True,
        can_be_creditor=True, payment_info="Pix para CPF: 123",
    )
    values.update(overrides)
    return Person(**values)  # type: ignore[arg-type]


def test_creditor_only_person_roundtrips_with_payment_info(session: Session) -> None:
    repo = PersonRepository(session)

    person_id = repo.add_person(_person("Matheus"))

    stored = repo.get_person(person_id)
    assert stored is not None
    assert stored.can_be_creditor is True
    assert stored.payment_info == "Pix para CPF: 123"
    assert (stored.can_own, stored.can_be_debtor) == (False, False)


def test_person_without_any_role_is_still_rejected(session: Session) -> None:
    repo = PersonRepository(session)

    with pytest.raises(InvalidRecordValueError, match="roles"):
        repo.add_person(_person("Zed", can_be_creditor=False))


def test_update_person_changes_creditor_fields(session: Session) -> None:
    repo = PersonRepository(session)
    person_id = repo.add_person(_person("Matheus"))

    repo.update_person(
        replace(_person("Matheus"), id=person_id, payment_info="Conta X ag 1", can_own=True)
    )

    stored = repo.get_person(person_id)
    assert stored is not None
    assert stored.payment_info == "Conta X ag 1" and stored.can_own is True


def test_list_active_creditors_filters_role_and_active_and_sorts(session: Session) -> None:
    repo = PersonRepository(session)
    repo.add_person(_person("Zeca"))
    repo.add_person(_person("Ana", can_own=True))
    repo.add_person(_person("Inativo", active=False))
    repo.add_person(_person("Dono", can_be_creditor=False, can_own=True))

    names = [p.name for p in repo.list_active_creditors()]

    assert names == ["Ana", "Zeca"]


def test_legacy_add_creates_non_creditor_with_empty_info(session: Session) -> None:
    repo = PersonRepository(session)

    stored = repo.get_person(repo.add(name="Sueli"))

    assert stored is not None
    assert stored.can_be_creditor is False and stored.payment_info == ""


def test_expense_creditor_id_roundtrips_and_updates(session: Session) -> None:
    refs = _refs(session)
    repo = ExpenseRepository(session)

    saved = repo.add(_debt_expense(refs))
    assert repo.get(saved.id).creditor_id == refs["creditor"]  # type: ignore[union-attr]
    other = PersonRepository(session).add_person(_person("Outro"))
    repo.update(replace(saved, creditor_id=other))

    assert repo.get(saved.id).creditor_id == other  # type: ignore[union-attr]


def test_payment_method_repository_accepts_person_debt(session: Session) -> None:
    method_id = PaymentMethodRepository(session).add(name="Dívida X", type="person_debt")

    assert ("Dívida X", "person_debt") in [
        (n, t) for i, n, t in PaymentMethodRepository(session).list_all() if i == method_id
    ]


def _refs(session: Session) -> dict[str, int]:
    people = PersonRepository(session)
    return {
        "owner": people.add_person(_person("Dono", can_be_creditor=False, can_own=True)),
        "creditor": people.add_person(_person("Matheus")),
        "category": CategoryRepository(session).add(name="Mobilidade", requires_debtor=False),
        "method": PaymentMethodRepository(session).add(name="Dívida teste", type="person_debt"),
    }


def _debt_expense(refs: dict[str, int], **overrides: object) -> Expense:
    values: dict[str, object] = dict(
        name="Moto", total_amount=30_000, ref_month=1, ref_year=2026,
        person_id=refs["owner"], category_id=refs["category"],
        payment_method_id=refs["method"], total_installments=3,
        creditor_id=refs["creditor"],
    )
    values.update(overrides)
    return Expense(**values)  # type: ignore[arg-type]


def _add_installments(session: Session, expense_id: int, count: int) -> list[Installment]:
    repo = InstallmentRepository(session)
    return [
        repo.add(Installment(expense_id=expense_id, number=n, amount=10_000,
                             due_date=date(2026, n, 11)))
        for n in range(1, count + 1)
    ]


def test_list_open_creditor_installments_returns_only_unpaid_of_creditor_expenses(
    session: Session,
) -> None:
    refs = _refs(session)
    debt = ExpenseRepository(session).add(_debt_expense(refs))
    plain = ExpenseRepository(session).add(_debt_expense(refs, creditor_id=None, name="Mercado"))
    paid, partial, open_ = _add_installments(session, debt.id, 3)
    _add_installments(session, plain.id, 1)
    payments = PaymentRepository(session)
    payments.add(Payment(installment_id=paid.id, date=date(2026, 1, 11), amount=10_000))
    payments.add(Payment(installment_id=partial.id, date=date(2026, 2, 11), amount=4_000))

    result = InstallmentRepository(session).list_open_creditor_installments()

    assert [i.id for i in result] == [partial.id, open_.id]
    assert {i.expense_id for i in result} == {debt.id}


def test_list_open_creditor_installments_is_empty_without_debts(session: Session) -> None:
    assert InstallmentRepository(session).list_open_creditor_installments() == []


# --- the 'Dívida com pessoa' payment method ---------------------------------


def test_ensure_person_debt_method_creates_it_once(session: Session) -> None:
    repo = PaymentMethodRepository(session)

    first = repo.ensure_person_debt_method()
    second = repo.ensure_person_debt_method()

    assert first == second
    assert [(n, t) for _i, n, t in repo.list_all() if t == "person_debt"] == [
        ("Dívida com pessoa", "person_debt")
    ]


def test_ensure_person_debt_method_reuses_an_existing_one_whatever_its_name(
    session: Session,
) -> None:
    repo = PaymentMethodRepository(session)
    existing = repo.add(name="Dívidas", type="person_debt")

    assert repo.ensure_person_debt_method() == existing
    assert len([m for m in repo.list_all() if m[2] == "person_debt"]) == 1


def test_ensure_person_debt_method_avoids_a_name_taken_by_another_type(
    session: Session,
) -> None:
    repo = PaymentMethodRepository(session)
    repo.add(name="Dívida com pessoa", type="cash")

    method_id = repo.ensure_person_debt_method()

    assert (method_id, "Dívida com pessoa (credor)", "person_debt") in repo.list_all()
