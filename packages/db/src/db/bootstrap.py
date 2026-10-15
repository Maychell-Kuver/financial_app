"""Programmatic Alembic bootstrap — run `upgrade head` at app startup.

The desktop entrypoint calls `run_migrations()` before opening any window so the
database schema is always current. Nobody edits the schema manually outside a
migration.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config

from db.session import get_app_dir

# alembic.ini lives at the workspace root; the migrations folder is inside the
# db package. Resolve both relative to this file so a frozen build still works.
_PACKAGE_ROOT = Path(__file__).resolve().parent
_MIGRATIONS_DIR = _PACKAGE_ROOT / "migrations"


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


def run_migrations(database_url: str | None = None) -> None:
    """Upgrade the database to the latest revision (`head`).

    Called at startup from the desktop entrypoint. Safe to run repeatedly:
    Alembic skips revisions already applied.

    Args:
        database_url: Override URL for tests; None uses the app-dir database.
    """
    config = build_alembic_config(database_url)
    command.upgrade(config, "head")


def database_exists() -> bool:
    """Return True if `financas.db` already exists in the app directory."""
    return (get_app_dir() / "financas.db").exists()
