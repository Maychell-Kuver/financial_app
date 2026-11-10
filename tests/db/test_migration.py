"""Migration 001 and schema integrity tests.

Validates that the real Alembic migration produces the schema described in
docs/database.md: the seven tables, the alembic stamp, the CHECK constraints,
and foreign-key enforcement.
"""

import pytest
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db.bootstrap import build_alembic_config

EXPECTED_TABLES = {
    "person",
    "category",
    "payment_method",
    "card",
    "expense",
    "installment",
    "payment",
}


def test_migration_creates_all_seven_tables(migrated_engine: Engine) -> None:
    tables = set(inspect(migrated_engine).get_table_names())
    assert EXPECTED_TABLES <= tables


def test_migration_stamps_revision_001(migrated_engine: Engine) -> None:
    # Contract change (credit-card-competence-month-fix): head is no longer
    # "001", so the stamp is compared with the real head from the script
    # directory. Intent kept: the migration run must stamp alembic_version.
    head = ScriptDirectory.from_config(build_alembic_config()).get_current_head()
    with migrated_engine.connect() as conn:
        version = conn.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar()
    assert version == head


def test_expense_has_period_and_debtor_indexes(migrated_engine: Engine) -> None:
    index_names = {i["name"] for i in inspect(migrated_engine).get_indexes("expense")}
    assert "idx_expense_period" in index_names
    assert "idx_expense_debtor" in index_names


def test_foreign_keys_are_enforced(session: Session) -> None:
    # person_id 999 does not exist → SQLite rejects the INSERT immediately.
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO expense "
                "(name, total_amount, ref_month, ref_year, person_id, "
                " category_id, payment_method_id, total_installments) "
                "VALUES ('x', 100, 9, 2026, 999, 1, 1, 1)"
            )
        )
    session.rollback()


def test_ref_month_check_rejects_out_of_range(session: Session) -> None:
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO expense "
                "(name, total_amount, ref_month, ref_year, person_id, "
                " category_id, payment_method_id, total_installments) "
                "VALUES ('x', 100, 13, 2026, 1, 1, 1, 1)"
            )
        )
    session.rollback()


def test_payment_method_type_check_rejects_unknown_type(session: Session) -> None:
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO payment_method (name, type) VALUES ('bad', 'crypto')"
            )
        )
    session.rollback()
