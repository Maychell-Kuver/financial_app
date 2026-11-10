"""Backup-before-migrations tests (credit-card-competence-month-fix, task 4.6).

`backup_database_before_migrations` copies the SQLite file to
`<dbname>.bak-YYYYMMDD-HHMMSS` next to it whenever revisions are pending, and
`run_migrations` must call it first so no migration runs without a backup.
"""
import inspect
import json
import logging
import re
import sqlite3
from pathlib import Path

import pytest
from alembic import command

from db import bootstrap
from db.bootstrap import (
    backup_database_before_migrations,
    build_alembic_config,
    run_migrations,
)

BACKUP_SUFFIX = re.compile(r"\.bak-\d{8}-\d{6}$")
REQUIRED_LOG_KEYS = {"source", "backup", "from_revision", "to_revision"}


class FailingSqlite:
    """Named fake for the `sqlite3` module: every connection attempt fails."""

    Error = sqlite3.Error

    @staticmethod
    def connect(*args: object, **kwargs: object) -> None:
        raise sqlite3.OperationalError("simulated copy failure")


def _seed_marker(path: Path) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.execute("INSERT INTO person (id, name) VALUES (1, 'Ana')")
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def pending_db(tmp_path: Path) -> tuple[Path, str]:
    """File database at revision 001 holding one person row."""
    path = tmp_path / "financas.db"
    url = f"sqlite:///{path}"
    command.upgrade(build_alembic_config(url), "001")
    _seed_marker(path)
    return path, url


def _backups(directory: Path) -> list[Path]:
    return [p for p in directory.iterdir() if BACKUP_SUFFIX.search(p.name)]


def _current_revision(path: Path) -> str | None:
    conn = sqlite3.connect(path)
    try:
        row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def _json_records(caplog: pytest.LogCaptureFixture) -> list[dict]:
    records: list[dict] = []
    for record in caplog.records:
        try:
            parsed = json.loads(record.getMessage())
        except ValueError:
            continue
        if isinstance(parsed, dict):
            records.append(parsed)
    return records


def test_pending_revisions_create_backup_in_same_directory(
    pending_db: tuple[Path, str],
) -> None:
    path, url = pending_db
    backup = backup_database_before_migrations(url)
    assert backup is not None
    assert backup.parent == path.parent
    assert backup.name.startswith("financas.db.bak-")
    assert BACKUP_SUFFIX.search(backup.name)
    assert backup.exists()


def test_backup_logs_structured_json(
    pending_db: tuple[Path, str], caplog: pytest.LogCaptureFixture
) -> None:
    path, url = pending_db
    with caplog.at_level(logging.INFO):
        backup = backup_database_before_migrations(url)
    matching = [r for r in _json_records(caplog) if REQUIRED_LOG_KEYS <= r.keys()]
    assert len(matching) == 1
    assert matching[0]["backup"] == str(backup)
    assert Path(matching[0]["source"]) == path
    assert matching[0]["from_revision"] == "001"
    assert matching[0]["to_revision"]


def test_backup_is_valid_sqlite_with_pre_migration_data(
    pending_db: tuple[Path, str],
) -> None:
    _, url = pending_db
    backup = backup_database_before_migrations(url)
    assert backup is not None
    conn = sqlite3.connect(backup)
    try:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("SELECT name FROM person").fetchall() == [("Ana",)]
        assert conn.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "001",
        )
    finally:
        conn.close()


def test_database_at_head_returns_none_and_creates_no_file(tmp_path: Path) -> None:
    path = tmp_path / "financas.db"
    url = f"sqlite:///{path}"
    run_migrations(url)
    before = set(tmp_path.iterdir())
    assert backup_database_before_migrations(url) is None
    assert set(tmp_path.iterdir()) == before


def test_fresh_install_without_file_returns_none(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'financas.db'}"
    assert backup_database_before_migrations(url) is None
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("url", ["sqlite:///:memory:", "sqlite://"])
def test_in_memory_url_returns_none(url: str) -> None:
    assert backup_database_before_migrations(url) is None


def test_run_migrations_creates_backup_then_reaches_head(
    pending_db: tuple[Path, str],
) -> None:
    path, url = pending_db
    run_migrations(url)
    assert len(_backups(path.parent)) == 1
    assert _current_revision(path) != "001"


def test_copy_failure_aborts_and_applies_no_migration(
    pending_db: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    path, url = pending_db
    monkeypatch.setattr(bootstrap, "sqlite3", FailingSqlite, raising=False)
    with pytest.raises(Exception):
        run_migrations(url)
    assert _current_revision(path) == "001"
    assert _backups(path.parent) == []


def test_run_migrations_signature_unchanged() -> None:
    params = inspect.signature(run_migrations).parameters
    assert list(params) == ["database_url"]
    assert params["database_url"].default is None
