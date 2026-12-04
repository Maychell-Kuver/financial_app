import shutil
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Card, Expense, Installment, Payment
from db.bootstrap import run_migrations
from db.session import create_db_engine, create_session_factory

# Database fixtures shared by tests/db, tests/ui and tests/desktop.
#
# Each test gets a fresh temp-file SQLite database already upgraded to head
# and `PRAGMA foreign_keys = ON` enforced on every connection (via
# create_db_engine). A temp file is used instead of `:memory:` because Alembic
# opens its own connection; an in-memory database would not be shared between
# the migration run and the test session.
#
# Speed: running the 5 Alembic revisions per test cost ~0.11s x 400+ tests
# (~50s of setup). Now the production bootstrap (run_migrations) migrates ONE
# template file per session, so the migration itself is still exercised, and
# every test gets a byte copy of it. Migration-specific tests (test_migration_00x, backup tests)
# keep driving Alembic directly on their own files.


@pytest.fixture(scope="session")
def migrated_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return a SQLite file upgraded to head via the real Alembic bootstrap.

    Never write to it: tests receive copies (see `db_url`).
    """
    template = tmp_path_factory.mktemp("db_template") / "template_financas.db"
    run_migrations(f"sqlite:///{template}")
    return template


@pytest.fixture
def db_url(tmp_path: Path, migrated_template: Path) -> str:
    """Return a sqlite:// URL for a throwaway, already-migrated copy in tmp_path."""
    db_file = tmp_path / "test_financas.db"
    shutil.copyfile(migrated_template, db_file)
    return f"sqlite:///{db_file}"


@pytest.fixture
def migrated_engine(db_url: str) -> Iterator[Engine]:
    """Yield an engine pointed at a database already upgraded to head."""
    engine = create_db_engine(db_url)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(migrated_engine: Engine) -> sessionmaker[Session]:
    """Return a sessionmaker bound to the migrated engine.

    The ui layer is the owner of the transaction (unit of work), so viewmodels
    take a factory and open their own sessions.
    """
    return create_session_factory(migrated_engine)


@pytest.fixture
def session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """Yield a session bound to the migrated engine; rolls back on teardown."""
    db_session = session_factory()
    try:
        yield db_session
    finally:
        db_session.rollback()
        db_session.close()


def make_installment(**kwargs) -> Installment:
    """Return an Installment with sensible defaults, overrideable via kwargs.

    Example:
        >>> make_installment(amount=25_000)
        Installment(expense_id=1, number=1, amount=25000, ...)
    """
    defaults: dict = {
        "expense_id": 1,
        "number": 1,
        "amount": 10_000,
        "due_date": date(2026, 10, 10),
    }
    return Installment(**{**defaults, **kwargs})


def make_payment(**kwargs) -> Payment:
    """Return a Payment with sensible defaults, overrideable via kwargs.

    Example:
        >>> make_payment(amount=5_000)
        Payment(installment_id=1, date=date(2026, 10, 10), amount=5000, ...)
    """
    defaults: dict = {
        "installment_id": 1,
        "date": date(2026, 10, 10),
        "amount": 10_000,
    }
    return Payment(**{**defaults, **kwargs})


def make_expense(**kwargs) -> Expense:
    """Return an Expense with sensible defaults, overrideable via kwargs.

    Example:
        >>> make_expense(total_amount=25_000)
        Expense(name='Airbnb Chalé', total_amount=25000, ...)
    """
    defaults: dict = {
        "name": "Airbnb Chalé",
        "total_amount": 50_000,
        "ref_month": 9,
        "ref_year": 2026,
        "person_id": 1,
        "category_id": 2,
        "payment_method_id": 3,
        "total_installments": 1,
    }
    return Expense(**{**defaults, **kwargs})


def make_card(**kwargs) -> Card:
    """Return a Card with sensible defaults, overrideable via kwargs.

    Example:
        >>> make_card(due_day=15)
        Card(payment_method_id=3, nickname='Nubank', ..., due_day=15, ...)
    """
    defaults: dict = {
        "payment_method_id": 3,
        "nickname": "Nubank",
        "bank": "Nubank",
        "closing_day": 3,
        "due_day": 10,
    }
    return Card(**{**defaults, **kwargs})
