"""PaymentMethodRepository write-side tests (card-management, TDD red phase).

Cover `update_name`, `delete` and `find_id_by_name_casefold`, plus a guard that
`add` and `list_all` keep their current behavior. Real migrated SQLite, no mocks.

Until the new exceptions exist in `db.repositories`, this module fails at import
(ImportError) — the expected red state.
"""

from db.repositories import RecordNotFoundError, InvalidRecordValueError, PaymentMethodInUseError

import pytest
from sqlalchemy.orm import Session

from core.domain import Expense
from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    PaymentMethodRepository,
    PersonRepository,
)

MISSING_ID = 98765


def _seed_expense_using(session: Session, payment_method_id: int) -> None:
    """Persist one expense that references `payment_method_id`."""
    person_id = PersonRepository(session).add(name="Sueli")
    category_id = CategoryRepository(session).add(name="Mercado", requires_debtor=False)
    ExpenseRepository(session).add(
        Expense(
            name="Feira",
            total_amount=10_000,
            ref_month=10,
            ref_year=2026,
            person_id=person_id,
            category_id=category_id,
            payment_method_id=payment_method_id,
            total_installments=1,
        )
    )


# --- update_name ------------------------------------------------------------


def test_update_name_renames_and_keeps_other_attributes(session: Session) -> None:
    repo = PaymentMethodRepository(session)
    pm_id = repo.add(name="Nubank", type="card")
    other_id = repo.add(name="Dinheiro", type="cash")

    repo.update_name(pm_id, "Nubank Roxo")

    rows = set(repo.list_all())
    assert rows == {(pm_id, "Nubank Roxo", "card"), (other_id, "Dinheiro", "cash")}


def test_update_name_missing_id_raises_not_found_with_id(session: Session) -> None:
    repo = PaymentMethodRepository(session)
    with pytest.raises(RecordNotFoundError) as exc_info:
        repo.update_name(MISSING_ID, "Qualquer")
    assert str(MISSING_ID) in str(exc_info.value)


@pytest.mark.parametrize("bad_name", ["", "   ", "x" * 101], ids=["empty", "spaces", "101chars"])
def test_update_name_invalid_value_raises_and_preserves_name(
    session: Session, bad_name: str
) -> None:
    repo = PaymentMethodRepository(session)
    pm_id = repo.add(name="Nubank", type="card")

    with pytest.raises(InvalidRecordValueError):
        repo.update_name(pm_id, bad_name)

    assert repo.list_all() == [(pm_id, "Nubank", "card")]


def test_update_name_accepts_100_characters(session: Session) -> None:
    repo = PaymentMethodRepository(session)
    pm_id = repo.add(name="Nubank", type="card")
    long_name = "x" * 100

    repo.update_name(pm_id, long_name)

    assert repo.list_all() == [(pm_id, long_name, "card")]


# --- delete -----------------------------------------------------------------


def test_delete_removes_record_and_it_leaves_list_all(session: Session) -> None:
    repo = PaymentMethodRepository(session)
    gone = repo.add(name="Boleto", type="boleto")
    kept = repo.add(name="Dinheiro", type="cash")

    repo.delete(gone)

    assert repo.list_all() == [(kept, "Dinheiro", "cash")]


def test_delete_missing_id_raises_not_found_with_id(session: Session) -> None:
    repo = PaymentMethodRepository(session)
    with pytest.raises(RecordNotFoundError) as exc_info:
        repo.delete(MISSING_ID)
    assert str(MISSING_ID) in str(exc_info.value)


def test_delete_referenced_by_expense_raises_in_use_and_preserves_record(
    session: Session,
) -> None:
    repo = PaymentMethodRepository(session)
    pm_id = repo.add(name="Nubank", type="card")
    _seed_expense_using(session, pm_id)
    # Commit the seed so the rollback after the failed delete keeps it.
    session.commit()

    with pytest.raises(PaymentMethodInUseError):
        repo.delete(pm_id)

    session.rollback()
    assert (pm_id, "Nubank", "card") in repo.list_all()


# --- find_id_by_name_casefold -----------------------------------------------


@pytest.mark.parametrize(
    "query",
    ["nubank", "NUBANK", "  Nubank  "],
    ids=["lower", "upper", "surrounding-spaces"],
)
def test_find_id_by_name_casefold_matches_case_and_spaces(
    session: Session, query: str
) -> None:
    repo = PaymentMethodRepository(session)
    pm_id = repo.add(name="Nubank", type="card")
    assert repo.find_id_by_name_casefold(query) == pm_id


def test_find_id_by_name_casefold_matches_accents(session: Session) -> None:
    repo = PaymentMethodRepository(session)
    pm_id = repo.add(name="Ágil", type="card")
    assert repo.find_id_by_name_casefold("ágil") == pm_id


def test_find_id_by_name_casefold_returns_none_when_absent(session: Session) -> None:
    repo = PaymentMethodRepository(session)
    repo.add(name="Nubank", type="card")
    assert repo.find_id_by_name_casefold("Inexistente") is None


# --- add / list_all keep current behavior -----------------------------------


def test_add_and_list_all_behavior_unchanged(session: Session) -> None:
    repo = PaymentMethodRepository(session)
    assert repo.list_all() == []
    pm_id = repo.add(name="Pix", type="pix")
    assert isinstance(pm_id, int)
    assert repo.list_all() == [(pm_id, "Pix", "pix")]
