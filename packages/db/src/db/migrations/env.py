"""Alembic migration environment.

Binds autogenerate/compare to `Base.metadata` from the db package. The database
URL comes from `-x url=...` on the command line (used by tests), falling back to
`financas.db` in the app directory via `create_db_engine()`.
"""

from logging.config import fileConfig

from alembic import context

from db.base import Base
from db.session import create_db_engine
import db.models  # noqa: F401  — registers every model on Base.metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _resolve_url() -> str | None:
    """Return an override URL, or None to use the default `financas.db`.

    Checks, in order: `-x url=...` on the CLI, then the `url` key in the
    Alembic config attributes (set by db.bootstrap for programmatic/test runs).
    """
    x_args = context.get_x_argument(as_dictionary=True)
    if "url" in x_args:
        return x_args["url"]
    return config.attributes.get("url")


def run_migrations_offline() -> None:
    """Run migrations without a live DBAPI connection (emits SQL)."""
    url = _resolve_url() or create_db_engine().url.render_as_string(
        hide_password=False
    )
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _set_foreign_keys(connection, enabled: bool) -> None:
    """Toggle SQLite FK enforcement; only effective outside a transaction."""
    connection.exec_driver_sql(f"PRAGMA foreign_keys = {'ON' if enabled else 'OFF'}")
    connection.commit()


def run_migrations_online() -> None:
    """Run migrations against a live engine connection.

    FK enforcement is turned off while migrating: batch mode recreates tables
    (DROP + rename), and with FKs on SQLite rejects dropping `installment` while
    `payment` rows reference it, or would cascade-delete them (migration 002).
    """
    engine = create_db_engine(_resolve_url())
    with engine.connect() as connection:
        _set_foreign_keys(connection, False)
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,  # SQLite needs batch mode for ALTER
        )
        with context.begin_transaction():
            context.run_migrations()
        _set_foreign_keys(connection, True)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
