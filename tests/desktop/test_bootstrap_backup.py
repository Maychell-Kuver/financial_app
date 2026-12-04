"""Desktop bootstrap + backup + full upgrade integration tests (RED phase).

Covers spec task 4.9 (credit-card-competence-month-fix):
- an existing database at revision 001 gets a backup and is migrated;
- a fresh database is seeded without creating any backup;
- a 001 database with credit and non-credit expenses and payments goes through
  `run_migrations`: backup exists, data is corrected, payments still resolve to
  the same installments.

The app directory is redirected to tmp_path so nothing touches the real cwd.
Expected values are pinned by hand (independent of core) per the design.
"""

import sqlite3
from pathlib import Path

import pytest
from alembic import command

from db import bootstrap as db_bootstrap
from db import session as db_session_module
from db.bootstrap import build_alembic_config, run_migrations
from desktop.bootstrap import bootstrap_database

DB_FILENAME = "financas.db"
BACKUP_GLOB = "*.bak-*"


@pytest.fixture
def app_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point every app-dir lookup (db.session and db.bootstrap) at tmp_path."""
    monkeypatch.setattr(db_session_module, "get_app_dir", lambda: tmp_path)
    monkeypatch.setattr(db_bootstrap, "get_app_dir", lambda: tmp_path)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _db_path(app_dir: Path) -> Path:
    return app_dir / DB_FILENAME


def _db_url(app_dir: Path) -> str:
    return f"sqlite:///{_db_path(app_dir)}"


def _upgrade_to_001(app_dir: Path) -> None:
    """Create a database stopped at revision 001 (pre-fix schema)."""
    command.upgrade(build_alembic_config(_db_url(app_dir)), "001")


def _seed_legacy_rows(app_dir: Path) -> None:
    """Insert credit (2x, purchase 01/11/2026), pix expense, and a payment."""
    conn = sqlite3.connect(_db_path(app_dir))
    try:
        conn.executescript(
            """
            INSERT INTO person (id, name) VALUES (1, 'Maria');
            INSERT INTO category (id, name) VALUES (1, 'Mercado');
            INSERT INTO payment_method (id, name, type) VALUES (1, 'Nubank', 'card');
            INSERT INTO payment_method (id, name, type) VALUES (2, 'Pix', 'pix');
            INSERT INTO card (id, payment_method_id, nickname, bank, closing_day, due_day)
                VALUES (1, 1, 'Nubank', 'Nu', 3, 11);
            INSERT INTO expense (id, name, total_amount, purchase_date, ref_month,
                ref_year, person_id, category_id, payment_method_id, modality,
                total_installments)
                VALUES (1, 'TV', 20000, '2026-11-01', 11, 2026, 1, 1, 1, 'credit', 2);
            INSERT INTO installment (id, expense_id, number, amount, due_date)
                VALUES (10, 1, 1, 10000, '2026-12-11');
            INSERT INTO installment (id, expense_id, number, amount, due_date)
                VALUES (11, 1, 2, 10000, '2027-01-11');
            INSERT INTO expense (id, name, total_amount, purchase_date, ref_month,
                ref_year, person_id, category_id, payment_method_id, modality,
                total_installments)
                VALUES (2, 'Luz', 5000, NULL, 11, 2026, 1, 1, 2, NULL, 1);
            INSERT INTO installment (id, expense_id, number, amount, due_date)
                VALUES (20, 2, 1, 5000, '2026-11-20');
            INSERT INTO payment (id, installment_id, date, amount)
                VALUES (1, 10, '2026-12-11', 10000);
            INSERT INTO payment (id, installment_id, date, amount)
                VALUES (2, 20, '2026-11-20', 5000);
            """
        )
        conn.commit()
    finally:
        conn.close()


def _backups(app_dir: Path) -> list[Path]:
    return sorted(app_dir.glob(BACKUP_GLOB))


def _installments(app_dir: Path) -> dict[int, tuple[str, int, int]]:
    conn = sqlite3.connect(_db_path(app_dir))
    try:
        rows = conn.execute(
            "SELECT id, due_date, reference_month, reference_year FROM installment"
        ).fetchall()
    finally:
        conn.close()
    return {row[0]: (row[1], row[2], row[3]) for row in rows}


def _current_revision(path: Path) -> str:
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    finally:
        conn.close()


def _installment_columns(path: Path) -> list[str]:
    conn = sqlite3.connect(path)
    try:
        return [r[1] for r in conn.execute("PRAGMA table_info(installment)")]
    finally:
        conn.close()


def _person_count(app_dir: Path) -> int:
    conn = sqlite3.connect(_db_path(app_dir))
    try:
        return conn.execute("SELECT COUNT(*) FROM person").fetchone()[0]
    finally:
        conn.close()


# --- bootstrap_database on an existing database at revision 001 -------------


def test_existing_db_at_001_creates_backup_and_migrates(app_dir: Path) -> None:
    _upgrade_to_001(app_dir)
    _seed_legacy_rows(app_dir)

    bootstrap_database()

    backups = _backups(app_dir)
    assert len(backups) == 1
    assert _current_revision(_db_path(app_dir)) == "008"


def test_existing_db_backup_holds_pre_migration_state(app_dir: Path) -> None:
    _upgrade_to_001(app_dir)
    _seed_legacy_rows(app_dir)

    bootstrap_database()

    backup = _backups(app_dir)[0]
    assert _current_revision(backup) == "001"
    assert "reference_month" not in _installment_columns(backup)
    conn = sqlite3.connect(backup)
    try:
        due = conn.execute("SELECT due_date FROM installment WHERE id = 10").fetchone()
    finally:
        conn.close()
    assert due == ("2026-12-11",)


def test_existing_db_is_not_reseeded(app_dir: Path) -> None:
    _upgrade_to_001(app_dir)
    _seed_legacy_rows(app_dir)

    bootstrap_database()

    assert _person_count(app_dir) == 1  # only the legacy 'Maria'


# --- bootstrap_database on a fresh database ---------------------------------


def test_fresh_database_seeds_without_backup(app_dir: Path) -> None:
    assert not _db_path(app_dir).exists()

    bootstrap_database()

    assert _db_path(app_dir).exists()
    assert _backups(app_dir) == []
    assert _person_count(app_dir) >= 1  # default person seeded
    assert _current_revision(_db_path(app_dir)) == "008"


def test_second_startup_at_head_creates_no_backup(app_dir: Path) -> None:
    bootstrap_database()

    bootstrap_database()

    assert _backups(app_dir) == []


# --- full upgrade integration through run_migrations ------------------------


def test_full_upgrade_backs_up_and_corrects_credit_data(app_dir: Path) -> None:
    _upgrade_to_001(app_dir)
    _seed_legacy_rows(app_dir)

    run_migrations(_db_url(app_dir))

    assert len(_backups(app_dir)) == 1
    rows = _installments(app_dir)
    # Credit 2x, purchase 01/11/2026, closing 3 / due 11: closes in November,
    # due day (11) > closing day (3) so installment 1 is due 11/11/2026.
    # Invoice rule: day 1 <= closing 3, so competence is the previous month.
    assert rows[10] == ("2026-11-11", 10, 2026)
    assert rows[11] == ("2026-12-11", 11, 2026)


def test_full_upgrade_keeps_non_credit_due_date(app_dir: Path) -> None:
    _upgrade_to_001(app_dir)
    _seed_legacy_rows(app_dir)

    run_migrations(_db_url(app_dir))

    assert _installments(app_dir)[20] == ("2026-11-20", 11, 2026)


def test_full_upgrade_keeps_payments_linked_to_same_installments(
    app_dir: Path,
) -> None:
    _upgrade_to_001(app_dir)
    _seed_legacy_rows(app_dir)

    run_migrations(_db_url(app_dir))

    conn = sqlite3.connect(_db_path(app_dir))
    try:
        joined = conn.execute(
            "SELECT p.id, i.id, i.expense_id, i.number FROM payment p "
            "JOIN installment i ON i.id = p.installment_id ORDER BY p.id"
        ).fetchall()
        ids = sorted(r[0] for r in conn.execute("SELECT id FROM installment"))
    finally:
        conn.close()
    assert joined == [(1, 10, 1, 1), (2, 20, 2, 1)]
    assert ids == [10, 11, 20]


# --- bootstrap_database on a database at 003 holding old-rule competence ----


def _set_old_rule_competence(app_dir: Path) -> None:
    """Rewrite credit competence as the old rule stored it (purchase month + N-1)."""
    conn = sqlite3.connect(_db_path(app_dir))
    try:
        conn.execute(
            "UPDATE installment SET reference_month = 11, reference_year = 2026 "
            "WHERE id = 10"
        )
        conn.execute(
            "UPDATE installment SET reference_month = 12, reference_year = 2026 "
            "WHERE id = 11"
        )
        conn.commit()
    finally:
        conn.close()


def test_db_at_003_with_old_rule_data_is_backed_up_and_corrected(
    app_dir: Path,
) -> None:
    command.upgrade(build_alembic_config(_db_url(app_dir)), "001")
    _seed_legacy_rows(app_dir)
    command.upgrade(build_alembic_config(_db_url(app_dir)), "003")
    _set_old_rule_competence(app_dir)

    bootstrap_database()

    assert len(_backups(app_dir)) == 1
    assert _current_revision(_backups(app_dir)[0]) == "003"
    assert _current_revision(_db_path(app_dir)) == "008"
    rows = _installments(app_dir)
    # Purchase day 1 <= closing 3: competence moves to the previous month.
    assert rows[10] == ("2026-11-11", 10, 2026)
    assert rows[11] == ("2026-12-11", 11, 2026)
    assert rows[20] == ("2026-11-20", 11, 2026)
    conn = sqlite3.connect(_db_path(app_dir))
    try:
        linked = conn.execute(
            "SELECT p.id, p.installment_id FROM payment p "
            "JOIN installment i ON i.id = p.installment_id ORDER BY p.id"
        ).fetchall()
    finally:
        conn.close()
    assert linked == [(1, 10), (2, 20)]
