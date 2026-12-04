"""save() validates split_debtor_ids as ACTIVE Debtors (person-registration Req 7.7).

Every split debtor must be an active person of type DEBTOR, read fresh from the
database. A Member, an inactive debtor or an unknown id is rejected with a
pt-BR error naming "devedor" and the offending id, and nothing is written.
"""

from datetime import date

from hypothesis import HealthCheck, given
from hypothesis import strategies as st

from tests.pbt import pbt_settings
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    PaymentMethodRepository,
)

from tests.ui.person_support import reset_person_tables, seed_person
from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel

_KINDS = ("member", "inactive_debtor", "unknown")


def _seed_refs(session_factory: sessionmaker[Session]) -> tuple[int, int]:
    """Seed one category and one payment method; return their ids."""
    with unit_of_work(session_factory) as session:
        category_id = CategoryRepository(session).add(
            name="Viagem", requires_debtor=True
        )
        method_id = PaymentMethodRepository(session).add(name="Pix", type="pix")
    return category_id, method_id


def _draft(
    owner_id: int, category_id: int, method_id: int, debtor_ids: list[int]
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
        debtor_id=None,
        split=True,
        split_debtor_ids=debtor_ids,
        card=None,
    )


def _bad_id(session_factory: sessionmaker[Session], kind: str) -> int:
    """Create an invalid split debtor of the given kind and return its id."""
    if kind == "member":
        return seed_person(session_factory, "Membro", type="member")
    if kind == "inactive_debtor":
        return seed_person(session_factory, "Inativo", type="debtor", active=False)
    return 99_999


def _count_expenses(session_factory: sessionmaker[Session]) -> int:
    with unit_of_work(session_factory) as session:
        return len(ExpenseRepository(session).list_by_period(2026, 9))


def _assert_rejected(result: object, bad_id: int, session_factory) -> None:
    assert result.ok is False  # type: ignore[attr-defined]
    joined = " ".join(result.errors).lower()  # type: ignore[attr-defined]
    assert "devedor" in joined
    assert str(bad_id) in joined
    assert _count_expenses(session_factory) == 0


# Feature: person-registration, Property 17 (split)
@pbt_settings(
    100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(kind=st.sampled_from(_KINDS), valid_count=st.integers(0, 2))
def test_split_rejects_non_active_debtor_and_writes_nothing(
    session_factory: sessionmaker[Session], kind: str, valid_count: int
) -> None:
    """Any invalid split debtor rejects the save, naming it, writing nothing."""
    reset_person_tables(session_factory)
    owner_id = seed_person(session_factory, "Dona", type="member")
    valid = [
        seed_person(session_factory, f"Dev{i}", type="debtor")
        for i in range(valid_count)
    ]
    bad_id = _bad_id(session_factory, kind)
    category_id, method_id = _ensure_refs(session_factory)

    result = ExpenseFormViewModel(session_factory).save(
        _draft(owner_id, category_id, method_id, [*valid, bad_id])
    )

    _assert_rejected(result, bad_id, session_factory)


def _ensure_refs(session_factory: sessionmaker[Session]) -> tuple[int, int]:
    """Return category/method ids, creating them once per database."""
    with unit_of_work(session_factory) as session:
        categories = CategoryRepository(session).list_all()
        methods = PaymentMethodRepository(session).list_all()
    if categories and methods:
        return categories[0][0], methods[0][0]
    return _seed_refs(session_factory)


def test_split_accepts_active_debtors(
    session_factory: sessionmaker[Session],
) -> None:
    """Active DEBTOR people in the split are accepted and persisted."""
    owner_id = seed_person(session_factory, "Dona", type="member")
    debtors = [seed_person(session_factory, n, type="debtor") for n in ("A", "B")]
    category_id, method_id = _seed_refs(session_factory)

    result = ExpenseFormViewModel(session_factory).save(
        _draft(owner_id, category_id, method_id, debtors)
    )

    assert result.ok is True
    assert _count_expenses(session_factory) == 3
