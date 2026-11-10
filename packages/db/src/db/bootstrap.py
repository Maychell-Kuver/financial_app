"""Programmatic Alembic bootstrap — run `upgrade head` at app startup.

The desktop entrypoint calls `run_migrations()` before opening any window so the
database schema is always current. Nobody edits the schema manually outside a
migration.

Before any pending revision is applied, `run_migrations()` copies the SQLite
file to `<dbname>.bak-YYYYMMDD-HHMMSS` next to it (credit-card-competence-month-fix,
Req 2.5): migration 003 rewrites credit due dates in place and its downgrade is a
no-op, so the backup is the only rollback path.
"""

import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from db.session import DATABASE_FILENAME, get_app_dir

# alembic.ini lives at the workspace root; the migrations folder is inside the
# db package. Resolve both relative to this file so a frozen build still works.
_PACKAGE_ROOT = Path(__file__).resolve().parent
_MIGRATIONS_DIR = _PACKAGE_ROOT / "migrations"
_BACKUP_TIMESTAMP_FORMAT = "%Y%m%d-%H%M%S"

_logger = logging.getLogger(__name__)


def build_alembic_config(database_url: str | None = None) -> Config:
    """Return an Alembic Config pointing at the packaged migrations folder.

    Args:
        database_url: Override URL (e.g. an in-memory SQLite for tests). When
            None, env.py resolves the default `financas.db` path.

    Example:
        >>> cfg = build_alembic_config("sqlite:///:memory:")
        >>> cfg.get_main_option("script_location") is not None
        True
    """
    config = Config()
    config.set_main_option("script_location", str(_MIGRATIONS_DIR))
    if database_url is not None:
        # env.py reads this attribute to build the engine (see _resolve_url).
        config.attributes["url"] = database_url
    return config


def _resolve_database_file(database_url: str | None) -> Path | None:
    """Return the SQLite file behind `database_url`, or None if not file-based.

    None means the app-dir `financas.db`. In-memory (`sqlite://`,
    `sqlite:///:memory:`) and non-SQLite URLs have no file to back up.
    """
    if database_url is None:
        return get_app_dir() / DATABASE_FILENAME
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return None
    if not url.database or url.database == ":memory:":
        return None
    return Path(url.database)


def _current_revision(db_file: Path) -> str | None:
    """Read the revision stamped in `alembic_version` (None if never migrated)."""
    engine = create_engine(f"sqlite:///{db_file}")
    try:
        with engine.connect() as connection:
            return MigrationContext.configure(connection).get_current_revision()
    finally:
        engine.dispose()


def _head_revision() -> str | None:
    """Return the head revision of the packaged migration scripts."""
    script = ScriptDirectory.from_config(build_alembic_config())
    return script.get_current_head()


def _backup_path_for(db_file: Path) -> Path:
    """Return `<dbname>.bak-YYYYMMDD-HHMMSS` in the same directory as `db_file`."""
    stamp = datetime.now().strftime(_BACKUP_TIMESTAMP_FORMAT)
    return db_file.with_name(f"{db_file.name}.bak-{stamp}")


def _copy_sqlite_file(source: Path, target: Path) -> None:
    """Copy `source` to `target` with the sqlite3 online backup API.

    The backup API yields a consistent snapshot even if another connection is
    open, which a plain file copy does not guarantee.
    """
    src = sqlite3.connect(source)
    try:
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def _log_backup(source: Path, backup: Path, from_rev: str | None, to_rev: str | None) -> None:
    """Emit the structured JSON record that documents a pre-migration backup."""
    record = {
        "event": "database_backup_before_migrations",
        "source": str(source),
        "backup": str(backup),
        "from_revision": from_rev,
        "to_revision": to_rev,
    }
    _logger.info(json.dumps(record))


def _perform_backup(db_file: Path, from_rev: str | None, to_rev: str | None) -> Path:
    """Copy `db_file` to a timestamped backup; log and re-raise on failure."""
    backup = _backup_path_for(db_file)
    try:
        _copy_sqlite_file(db_file, backup)
    except Exception as exc:
        _logger.error(json.dumps({
            "event": "database_backup_failed",
            "source": str(db_file),
            "backup": str(backup),
            "error": repr(exc),
        }))
        raise
    _log_backup(db_file, backup, from_rev, to_rev)
    return backup


def backup_database_before_migrations(database_url: str | None = None) -> Path | None:
    """Back up the SQLite file when Alembic revisions are pending.

    Returns None (and writes nothing) for in-memory/non-file URLs, a missing
    file (fresh install), or a database already at head. Otherwise copies the
    file to `<dbname>.bak-YYYYMMDD-HHMMSS` beside it and returns that path.
    Raises if the copy fails, so callers never migrate without a backup.

    Example:
        >>> backup_database_before_migrations("sqlite:///:memory:") is None
        True
    """
    db_file = _resolve_database_file(database_url)
    if db_file is None or not db_file.exists():
        return None
    from_rev = _current_revision(db_file)
    to_rev = _head_revision()
    if from_rev == to_rev:
        return None
    return _perform_backup(db_file, from_rev, to_rev)


def run_migrations(database_url: str | None = None) -> None:
    """Upgrade the database to the latest revision (`head`).

    Called at startup from the desktop entrypoint. Safe to run repeatedly:
    Alembic skips revisions already applied. A backup is taken first whenever
    revisions are pending; if it fails, no migration runs.

    Args:
        database_url: Override URL for tests; None uses the app-dir database.
    """
    backup_database_before_migrations(database_url)
    config = build_alembic_config(database_url)
    command.upgrade(config, "head")


def database_exists() -> bool:
    """Return True if `financas.db` already exists in the app directory."""
    return (get_app_dir() / "financas.db").exists()
