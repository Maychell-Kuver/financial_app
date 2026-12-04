"""Person roles (person-roles feature): one person can own AND owe.

Covers the combos (``ReferenceDataViewModel``), the save-time checks
(``ExpenseFormViewModel.save`` -> ``check_people``) and voucher ownership once
``Person.type`` is replaced by the independent ``can_own`` / ``can_be_debtor``
flags. A person with both flags is the "wife owes me" case: the owner (also a
debtor) can name another person as debtor but never themself.
"""

from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    PaymentMethodRepository,
)

from tests.ui.person_support import reset_person_tables, seed_person
from tests.ui.voucher_support import reset_voucher_tables
from ui.dto import ExpenseDraft, PersonRef, VoucherFormValues
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel
from ui.viewmodels.references import ReferenceDataViewModel
from ui.viewmodels.voucher_management import VoucherManagementViewModel

SessionFactory = sessionmaker[Session]
SAME_PERSON_TEXT = "mesma pessoa"


def _ensure_refs(session_factory: SessionFactory) -> tuple[int, int]:
    """Return (category requiring a debtor, pix method), creating them once."""
    with unit_of_work(session_factory) as session:
        categories = {n: i for i, n, _ in CategoryRepository(session).list_all()}
        methods = {n: i for i, n, _ in PaymentMethodRepository(session).list_all()}
        category_id = categories.get("Viagem") or CategoryRepository(session).add(
            name="Viagem", requires_debtor=True
        )
        method_id = methods.get("Pix") or PaymentMethodRepository(session).add(
            name="Pix", type="pix"
        )
    return category_id, method_id


def _draft(
    owner_id: int,
    category_id: int,
    method_id: int,
    debtor_id: int | None = None,
    split_ids: list[int] | None = None,
) -> ExpenseDraft:
    return ExpenseDraft(
        name="Airbnb",
        total_amount=10_000,
        ref_month=9,
        ref_year=2026,
        person_id=owner_id,
        category_id=category_id,
        payment_method_id=method_id,
        payment_method_type="pix",
        total_installments=1,
        purchase_date=date(2026, 9, 15),
        user_due_date=None,
        modality=None,
        debtor_id=debtor_id,
        split=split_ids is not None,
        split_debtor_ids=split_ids or [],
        card=None,
    )


def _count_expenses(session_factory: SessionFactory) -> int:
    with unit_of_work(session_factory) as session:
        return len(ExpenseRepository(session).list_by_period(2026, 9))


@pytest.fixture
def refs(session_factory: SessionFactory) -> tuple[int, int]:
    reset_person_tables(session_factory)
    return _ensure_refs(session_factory)


# ---------------------------------------------------------------- combos


def test_person_with_both_roles_is_listed_as_owner_and_as_debtor(
    session_factory: SessionFactory,
) -> None:
    reset_person_tables(session_factory)
    wife = seed_person(session_factory, "Esposa", type="both")
    friend = seed_person(session_factory, "Amigo", type="debtor")
    session = session_factory()
    try:
        vm = ReferenceDataViewModel(session)
        assert vm.owners() == [PersonRef(id=wife, name="Esposa")]
        assert vm.debtors() == [
            PersonRef(id=friend, name="Amigo"),
            PersonRef(id=wife, name="Esposa"),
        ]
    finally:
        session.close()


# ---------------------------------------------------------------- save


def test_owner_can_name_a_both_roles_person_as_debtor(
    session_factory: SessionFactory, refs: tuple[int, int]
) -> None:
    """The motivating case: Maychell owns the expense, his wife owes it."""
    owner = seed_person(session_factory, "Maychell", type="both")
    wife = seed_person(session_factory, "Esposa", type="both")

    result = ExpenseFormViewModel(session_factory).save(
        _draft(owner, *refs, debtor_id=wife)
    )

    assert result.ok is True
    assert _count_expenses(session_factory) == 1


def test_owner_and_debtor_cannot_be_the_same_person(
    session_factory: SessionFactory, refs: tuple[int, int]
) -> None:
    owner = seed_person(session_factory, "Maychell", type="both")

    result = ExpenseFormViewModel(session_factory).save(
        _draft(owner, *refs, debtor_id=owner)
    )

    assert result.ok is False
    joined = " ".join(result.errors)
    assert SAME_PERSON_TEXT in joined and str(owner) in joined
    assert _count_expenses(session_factory) == 0


def test_split_debtors_cannot_include_the_owner(
    session_factory: SessionFactory, refs: tuple[int, int]
) -> None:
    owner = seed_person(session_factory, "Maychell", type="both")
    wife = seed_person(session_factory, "Esposa", type="both")

    result = ExpenseFormViewModel(session_factory).save(
        _draft(owner, *refs, split_ids=[wife, owner])
    )

    assert result.ok is False
    joined = " ".join(result.errors)
    assert SAME_PERSON_TEXT in joined and str(owner) in joined
    assert _count_expenses(session_factory) == 0


def test_split_between_other_people_is_accepted(
    session_factory: SessionFactory, refs: tuple[int, int]
) -> None:
    owner = seed_person(session_factory, "Maychell", type="both")
    wife = seed_person(session_factory, "Esposa", type="both")
    friend = seed_person(session_factory, "Amigo", type="debtor")

    result = ExpenseFormViewModel(session_factory).save(
        _draft(owner, *refs, split_ids=[wife, friend])
    )

    assert result.ok is True


def test_debtor_only_person_still_cannot_own_an_expense(
    session_factory: SessionFactory, refs: tuple[int, int]
) -> None:
    friend = seed_person(session_factory, "Amigo", type="debtor")
    owner = seed_person(session_factory, "Maychell", type="member")

    result = ExpenseFormViewModel(session_factory).save(
        _draft(friend, *refs, debtor_id=owner)
    )

    assert result.ok is False
    assert _count_expenses(session_factory) == 0


def test_owner_only_person_still_cannot_be_a_debtor(
    session_factory: SessionFactory, refs: tuple[int, int]
) -> None:
    owner = seed_person(session_factory, "Maychell", type="member")
    other_member = seed_person(session_factory, "Outro", type="member")

    result = ExpenseFormViewModel(session_factory).save(
        _draft(owner, *refs, debtor_id=other_member)
    )

    assert result.ok is False
    assert "devedor" in " ".join(result.errors).lower()


# ---------------------------------------------------------------- vouchers


def _voucher_form(owner_id: int) -> VoucherFormValues:
    return VoucherFormValues("Alelo", owner_id, "800,00", "5", "12/2026")


def test_voucher_owner_may_also_be_a_debtor(session_factory: SessionFactory) -> None:
    reset_voucher_tables(session_factory)
    owner = seed_person(session_factory, "Maychell", type="both")
    vm = VoucherManagementViewModel(session_factory, today=lambda: date(2026, 12, 15))

    result = vm.create(_voucher_form(owner))

    assert result.ok is True


def test_voucher_owner_must_still_have_the_owner_role(
    session_factory: SessionFactory,
) -> None:
    reset_voucher_tables(session_factory)
    friend = seed_person(session_factory, "Amigo", type="debtor")
    vm = VoucherManagementViewModel(session_factory, today=lambda: date(2026, 12, 15))

    result = vm.create(_voucher_form(friend))

    assert result.ok is False
    assert [e.field for e in result.field_errors] == ["owner"]
