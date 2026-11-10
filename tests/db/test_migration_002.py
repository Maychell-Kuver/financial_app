"""Migration 002 tests — installment competence columns (reference_month/year).

A database is built at revision 001 through the real Alembic bootstrap, seeded
with installments via plain SQL, then upgraded to exactly revision 002 (not
head, so later migrations do not interfere with these assertions).
"""

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect

from db.bootstrap import build_alembic_config

INDEX_NAME = "idx_installment_reference"
NEW_COLUMNS = {"reference_month", "reference_year"}

# (id, number, due_date) — dates cross month and year boundaries on purpose.
SEEDED_INSTALLMENTS: list[tuple[int, int, str]] = [
    (1, 1, "2026-11-12"),
    (2, 2, "2027-01-05"),
    (3, 3, "2026-02-28"),
    (4, 1, "2030-12-31"),
]


@pytest.fixture
def url_001(tmp_path: Path) -> str:
    """URL of a file database sitting at revision 001 with seeded installments."""
    path = tmp_path / "mig002.db"
    url = f"sqlite:///{path}"
    command.upgrade(build_alembic_config(url), "001")
    _seed_installments(path)
    return url


def _seed_installments(path: Path) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.execute("INSERT INTO person (id, name) VALUES (1, 'Ana')")
        conn.execute("INSERT INTO category (id, name) VALUES (1, 'Food')")
        conn.execute(
            "INSERT INTO payment_method (id, name, type) VALUES (1, 'Pix', 'pix')"
        )
        conn.execute(
            "INSERT INTO expense (id, name, total_amount, ref_month, ref_year, "
            "person_id, category_id, payment_method_id, total_installments) "
            "VALUES (1, 'x', 1000, 11, 2026, 1, 1, 1, 4)"
        )
        conn.executemany(
            "INSERT INTO installment (id, expense_id, number, amount, due_date) "
            "VALUES (?, 1, ?, 250, ?)",
            SEEDED_INSTALLMENTS,
        )
        conn.commit()
    finally:
        conn.close()


def _upgrade_to_002(url: str) -> None:
    command.upgrade(build_alembic_config(url), "002")


def _columns(url: str) -> dict[str, dict]:
    engine = create_engine(url)
    try:
        return {c["name"]: c for c in inspect(engine).get_columns("installment")}
    finally:
        engine.dispose()


def _index_names(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return {i["name"] for i in inspect(engine).get_indexes("installment")}
    finally:
        engine.dispose()


def test_001_database_lacks_competence_columns(url_001: str) -> None:
    assert not NEW_COLUMNS & set(_columns(url_001))


def test_upgrade_adds_competence_columns(url_001: str) -> None:
    _upgrade_to_002(url_001)
    assert NEW_COLUMNS <= set(_columns(url_001))


def test_upgrade_backfills_month_and_year_from_due_date(url_001: str) -> None:
    _upgrade_to_002(url_001)
    conn = sqlite3.connect(url_001.removeprefix("sqlite:///"))
    try:
        rows = conn.execute(
            "SELECT id, reference_month, reference_year FROM installment "
            "ORDER BY id"
        ).fetchall()
    finally:
        conn.close()
    assert rows == [(1, 11, 2026), (2, 1, 2027), (3, 2, 2026), (4, 12, 2030)]


def test_upgrade_makes_competence_columns_not_null(url_001: str) -> None:
    _upgrade_to_002(url_001)
    columns = _columns(url_001)
    assert columns["reference_month"]["nullable"] is False
    assert columns["reference_year"]["nullable"] is False


def test_upgrade_creates_reference_index(url_001: str) -> None:
    _upgrade_to_002(url_001)
    assert INDEX_NAME in _index_names(url_001)


def test_upgrade_preserves_existing_installment_data(url_001: str) -> None:
    _upgrade_to_002(url_001)
    conn = sqlite3.connect(url_001.removeprefix("sqlite:///"))
    try:
        rows = conn.execute(
            "SELECT id, number, amount, due_date FROM installment ORDER BY id"
        ).fetchall()
    finally:
        conn.close()
    assert rows == [(i, n, 250, d) for i, n, d in SEEDED_INSTALLMENTS]


def test_downgrade_drops_index_and_columns(url_001: str) -> None:
    _upgrade_to_002(url_001)
    command.downgrade(build_alembic_config(url_001), "001")
    assert INDEX_NAME not in _index_names(url_001)
    assert not NEW_COLUMNS & set(_columns(url_001))


def test_downgrade_keeps_installment_rows(url_001: str) -> None:
    _upgrade_to_002(url_001)
    command.downgrade(build_alembic_config(url_001), "001")
    conn = sqlite3.connect(url_001.removeprefix("sqlite:///"))
    try:
        count = conn.execute("SELECT COUNT(*) FROM installment").fetchone()[0]
    finally:
        conn.close()
    assert count == len(SEEDED_INSTALLMENTS)
