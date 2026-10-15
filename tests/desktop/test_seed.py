"""Tests for the initial-data seeder (desktop.seed).

Seeding runs once, when the database is created for the first time. It inserts
the baseline payment methods (Dinheiro/Pix/Boleto), the default categories, and
the single person "Sueli". It must be idempotent: running it twice must not
duplicate rows, because a crash between migrate and seed could re-trigger it.

These tests use a real migrated SQLite session (see conftest) so the schema's
UNIQUE and CHECK constraints are exercised, not mocked.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from db.models import Category, PaymentMethod, Person
from desktop.seed import seed_initial_data


def _names(session: Session, model) -> list[str]:
    return list(session.scalars(select(model.name).order_by(model.id)))


def _count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def test_seeds_the_three_payment_methods(session: Session) -> None:
    seed_initial_data(session)
    session.flush()

    assert _names(session, PaymentMethod) == ["Dinheiro", "Pix", "Boleto"]


def test_payment_method_types_use_schema_vocabulary(session: Session) -> None:
    """Names are Portuguese; the `type` column uses the English CHECK values."""
    seed_initial_data(session)
    session.flush()

    rows = session.execute(
        select(PaymentMethod.name, PaymentMethod.type).order_by(PaymentMethod.id)
    ).all()

    assert rows == [("Dinheiro", "cash"), ("Pix", "pix"), ("Boleto", "boleto")]


def test_seeds_the_default_categories(session: Session) -> None:
    seed_initial_data(session)
    session.flush()

    assert _names(session, Category) == [
        "Mercado",
        "Contas fixas",
        "Lazer",
        "Saúde",
        "Devem",
    ]


def test_only_devem_category_requires_a_debtor(session: Session) -> None:
    seed_initial_data(session)
    session.flush()

    flags = session.execute(
        select(Category.name, Category.requires_debtor).order_by(Category.id)
    ).all()

    requiring = {name for name, requires in flags if requires == 1}
    assert requiring == {"Devem"}


def test_seeds_sueli_as_the_only_person(session: Session) -> None:
    seed_initial_data(session)
    session.flush()

    assert _names(session, Person) == ["Sueli"]


def test_seeding_is_idempotent(session: Session) -> None:
    """Running the seeder twice must not duplicate any baseline row."""
    seed_initial_data(session)
    session.flush()
    seed_initial_data(session)
    session.flush()

    assert _count(session, PaymentMethod) == 3
    assert _count(session, Category) == 5
    assert _count(session, Person) == 1
