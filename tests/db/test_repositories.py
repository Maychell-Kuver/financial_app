"""Repository tests — written before the implementation (TDD red phase).

These tests define the contract for the SQLite repositories that live in
`db.repositories`. Repositories translate between the pure `core.domain`
dataclasses (which never import SQLAlchemy) and the ORM models.

Each repository takes a Session via its constructor (dependency injection) and
speaks in domain dataclasses: `add` returns the entity with its `id` populated,
`get` returns the entity or None, `list_all` returns every row.

Until `db.repositories` exists, these tests fail at import — that is the
expected red state driving the implementation.
"""

from datetime import date

import pytest
from sqlalchemy.orm import Session

from core.domain import Card, Expense, Installment, Payment

# These imports do not resolve yet — implementing db.repositories turns them green.
from db.repositories import (
    CardRepository,
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PaymentRepository,
    PersonRepository,
)


# --- seed helpers ---------------------------------------------------------


def _name_to_id(session: Session, table: str, name: str) -> int | None:
    """Return the id of a row matching `name`, or None — keeps seeds idempotent.

    person/category/payment_method all have a UNIQUE name, so a test that seeds
    the same fixture twice must reuse the existing row instead of re-inserting.
    """
    from sqlalchemy import text

    row = session.execute(
        text(f"SELECT id FROM {table} WHERE name = :name"), {"name": name}
    ).first()
    return row[0] if row is not None else None


def _seed_person(session: Session, name: str = "Sueli") -> int:
    existing = _name_to_id(session, "person", name)
    if existing is not None:
        return existing
    return PersonRepository(session).add(name=name)


def _seed_category(session: Session, name: str = "Mercado") -> int:
    existing = _name_to_id(session, "category", name)
    if existing is not None:
        return existing
    return CategoryRepository(session).add(name=name, requires_debtor=False)


def _seed_cash_method(session: Session, name: str = "Dinheiro") -> int:
    existing = _name_to_id(session, "payment_method", name)
    if existing is not None:
        return existing
    return PaymentMethodRepository(session).add(name=name, type="cash")


def _seed_card_method(session: Session, name: str = "Nubank") -> int:
    existing = _name_to_id(session, "payment_method", name)
    if existing is not None:
        return existing
    return PaymentMethodRepository(session).add(name=name, type="card")


def _seed_base_expense(session: Session, **overrides) -> Expense:
    person_id = _seed_person(session)
    category_id = _seed_category(session)
    pm_id = _seed_cash_method(session)
    defaults = dict(
        name="Feira",
        total_amount=10_000,
        ref_month=10,
        ref_year=2026,
        person_id=person_id,
        category_id=category_id,
        payment_method_id=pm_id,
        total_installments=1,
    )
    defaults.update(overrides)
    return Expense(**defaults)


# --- PersonRepository -----------------------------------------------------


def test_person_add_returns_id(session: Session) -> None:
    repo = PersonRepository(session)
    person_id = repo.add(name="Sueli")
    assert isinstance(person_id, int)


def test_person_get_returns_name(session: Session) -> None:
    repo = PersonRepository(session)
    person_id = repo.add(name="Sueli")
    assert repo.get(person_id) == "Sueli"


def test_person_list_all_returns_every_name(session: Session) -> None:
    repo = PersonRepository(session)
    repo.add(name="Sueli")
    repo.add(name="Pai")
    assert set(repo.list_all()) == {"Sueli", "Pai"}


# --- CategoryRepository ---------------------------------------------------


def test_category_requires_debtor_persisted(session: Session) -> None:
    repo = CategoryRepository(session)
    cat_id = repo.add(name="Devem", requires_debtor=True)
    assert repo.requires_debtor(cat_id) is True


def test_category_default_requires_debtor_false(session: Session) -> None:
    repo = CategoryRepository(session)
    cat_id = repo.add(name="Mercado", requires_debtor=False)
    assert repo.requires_debtor(cat_id) is False


# --- CardRepository -------------------------------------------------------


def test_card_add_and_get_round_trip(session: Session) -> None:
    pm_id = _seed_card_method(session)
    repo = CardRepository(session)
    card = Card(
        payment_method_id=pm_id,
        nickname="Nubank",
        bank="Nubank",
        closing_day=3,
        due_day=10,
    )
    saved = repo.add(card)
    assert saved.id is not None

    loaded = repo.get(saved.id)
    assert loaded is not None
    assert loaded.due_day == 10
    assert loaded.nickname == "Nubank"


def test_card_get_missing_returns_none(session: Session) -> None:
    repo = CardRepository(session)
    assert repo.get(999) is None


# --- ExpenseRepository ----------------------------------------------------


def test_expense_add_populates_id(session: Session) -> None:
    repo = ExpenseRepository(session)
    saved = repo.add(_seed_base_expense(session))
    assert saved.id is not None


def test_expense_round_trip_preserves_fields(session: Session) -> None:
    repo = ExpenseRepository(session)
    saved = repo.add(_seed_base_expense(session, total_amount=25_000))
    loaded = repo.get(saved.id)
    assert loaded is not None
    assert loaded.total_amount == 25_000
    assert loaded.ref_month == 10
    assert loaded.name == "Feira"


def test_expense_list_by_period_filters_year_and_month(session: Session) -> None:
    repo = ExpenseRepository(session)
    repo.add(_seed_base_expense(session, name="Out", ref_month=10, ref_year=2026))
    repo.add(_seed_base_expense(session, name="Nov", ref_month=11, ref_year=2026))

    october = repo.list_by_period(year=2026, month=10)
    names = {e.name for e in october}
    assert names == {"Out"}


def test_expense_persists_group_id_and_debtor(session: Session) -> None:
    person_id = _seed_person(session, "Sueli")
    debtor_id = _seed_person(session, "Pai")
    category_id = _seed_category(session)
    pm_id = _seed_cash_method(session)
    repo = ExpenseRepository(session)
    saved = repo.add(
        Expense(
            name="Airbnb",
            total_amount=25_000,
            ref_month=9,
            ref_year=2026,
            person_id=person_id,
            category_id=category_id,
            payment_method_id=pm_id,
            total_installments=1,
            group_id=42,
            debtor_id=debtor_id,
        )
    )
    loaded = repo.get(saved.id)
    assert loaded is not None
    assert loaded.group_id == 42
    assert loaded.debtor_id == debtor_id


# --- InstallmentRepository ------------------------------------------------


def test_installment_add_and_list_by_expense(session: Session) -> None:
    expense = ExpenseRepository(session).add(_seed_base_expense(session))
    repo = InstallmentRepository(session)
    repo.add(
        Installment(
            expense_id=expense.id,
            number=1,
            amount=5_000,
            due_date=date(2026, 11, 10),
        )
    )
    repo.add(
        Installment(
            expense_id=expense.id,
            number=2,
            amount=5_000,
            due_date=date(2026, 12, 10),
        )
    )
    installments = repo.list_by_expense(expense.id)
    assert len(installments) == 2
    assert {i.number for i in installments} == {1, 2}


def test_installment_due_date_round_trips_as_date(session: Session) -> None:
    expense = ExpenseRepository(session).add(_seed_base_expense(session))
    repo = InstallmentRepository(session)
    saved = repo.add(
        Installment(
            expense_id=expense.id,
            number=1,
            amount=10_000,
            due_date=date(2026, 10, 10),
        )
    )
    loaded = repo.get(saved.id)
    assert loaded is not None
    assert loaded.due_date == date(2026, 10, 10)


# --- PaymentRepository ----------------------------------------------------


def test_payment_add_and_total_paid(session: Session) -> None:
    expense = ExpenseRepository(session).add(_seed_base_expense(session))
    installment = InstallmentRepository(session).add(
        Installment(
            expense_id=expense.id,
            number=1,
            amount=25_000,
            due_date=date(2026, 10, 10),
        )
    )
    repo = PaymentRepository(session)
    repo.add(Payment(installment_id=installment.id, date=date(2026, 10, 5), amount=10_000))
    repo.add(Payment(installment_id=installment.id, date=date(2026, 10, 20), amount=15_000))

    assert repo.total_paid_for_installment(installment.id) == 25_000


def test_total_paid_is_zero_when_no_payments(session: Session) -> None:
    expense = ExpenseRepository(session).add(_seed_base_expense(session))
    installment = InstallmentRepository(session).add(
        Installment(
            expense_id=expense.id,
            number=1,
            amount=25_000,
            due_date=date(2026, 10, 10),
        )
    )
    repo = PaymentRepository(session)
    assert repo.total_paid_for_installment(installment.id) == 0


def test_payment_list_by_installment(session: Session) -> None:
    expense = ExpenseRepository(session).add(_seed_base_expense(session))
    installment = InstallmentRepository(session).add(
        Installment(
            expense_id=expense.id,
            number=1,
            amount=25_000,
            due_date=date(2026, 10, 10),
        )
    )
    repo = PaymentRepository(session)
    repo.add(Payment(installment_id=installment.id, date=date(2026, 10, 5), amount=10_000))
    payments = repo.list_by_installment(installment.id)
    assert len(payments) == 1
    assert payments[0].amount == 10_000


# --- Read helpers aditivos (Requirement 3) --------------------------------
#
# TDD red phase: these assert the shape and content of the new, additive read
# helpers used to populate the UI dropdowns. They must not change the existing
# method signatures (e.g. PersonRepository.list_all stays list[str]).


def _seed_card(
    session: Session,
    *,
    pm_name: str = "Nubank",
    nickname: str = "Nubank Roxinho",
    due_day: int = 10,
) -> tuple[int, int]:
    """Seed a card payment method plus its card; return (pm_id, card_id)."""
    pm_id = _seed_card_method(session, name=pm_name)
    card = CardRepository(session).add(
        Card(
            payment_method_id=pm_id,
            nickname=nickname,
            bank="Nubank",
            closing_day=3,
            due_day=due_day,
        )
    )
    return pm_id, card.id


# --- PersonRepository.list_with_ids ---------------------------------------


def test_person_list_with_ids_returns_id_name_pairs(session: Session) -> None:
    repo = PersonRepository(session)
    sueli = repo.add(name="Sueli")
    pai = repo.add(name="Pai")
    assert set(repo.list_with_ids()) == {(sueli, "Sueli"), (pai, "Pai")}


def test_person_list_with_ids_empty_returns_empty_list(session: Session) -> None:
    assert PersonRepository(session).list_with_ids() == []


def test_person_list_all_still_returns_names_only(session: Session) -> None:
    """The additive helper must leave the existing list_all signature intact."""
    repo = PersonRepository(session)
    repo.add(name="Sueli")
    assert repo.list_all() == ["Sueli"]


# --- CategoryRepository.list_all ------------------------------------------


def test_category_list_all_returns_id_name_requires_debtor(session: Session) -> None:
    repo = CategoryRepository(session)
    mercado = repo.add(name="Mercado", requires_debtor=False)
    devem = repo.add(name="Devem", requires_debtor=True)
    assert set(repo.list_all()) == {
        (mercado, "Mercado", False),
        (devem, "Devem", True),
    }


def test_category_list_all_requires_debtor_is_bool(session: Session) -> None:
    repo = CategoryRepository(session)
    repo.add(name="Devem", requires_debtor=True)
    (_id, _name, requires_debtor), = repo.list_all()
    assert requires_debtor is True


def test_category_list_all_empty_returns_empty_list(session: Session) -> None:
    assert CategoryRepository(session).list_all() == []


# --- PaymentMethodRepository.list_all -------------------------------------


def test_payment_method_list_all_returns_id_name_type(session: Session) -> None:
    repo = PaymentMethodRepository(session)
    cash = repo.add(name="Dinheiro", type="cash")
    card = repo.add(name="Nubank", type="card")
    assert set(repo.list_all()) == {
        (cash, "Dinheiro", "cash"),
        (card, "Nubank", "card"),
    }


def test_payment_method_list_all_empty_returns_empty_list(session: Session) -> None:
    assert PaymentMethodRepository(session).list_all() == []


# --- CardRepository.list_all ----------------------------------------------


def test_card_list_all_returns_id_nickname_pm_id_due_day(session: Session) -> None:
    pm_id, card_id = _seed_card(session, nickname="Nubank Roxinho", due_day=10)
    rows = CardRepository(session).list_all()
    assert rows == [(card_id, "Nubank Roxinho", pm_id, 10)]


def test_card_list_all_empty_returns_empty_list(session: Session) -> None:
    assert CardRepository(session).list_all() == []


# --- CardRepository.get_by_payment_method ---------------------------------


def test_card_get_by_payment_method_returns_matching_card(session: Session) -> None:
    pm_id, card_id = _seed_card(session, due_day=15)
    card = CardRepository(session).get_by_payment_method(pm_id)
    assert card is not None
    assert card.id == card_id
    assert card.payment_method_id == pm_id
    assert card.due_day == 15


def test_card_get_by_payment_method_missing_returns_none(session: Session) -> None:
    assert CardRepository(session).get_by_payment_method(999) is None
