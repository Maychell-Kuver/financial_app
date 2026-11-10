"""Startup database bootstrap — migrate, then seed on first launch only.

Called once at app startup, before any window opens. The order is load-bearing:
`database_exists()` must be read BEFORE `run_migrations()`, because migrating
creates the database file and would make the "is this a fresh install?" check
always return True afterwards.
"""

import logging

from sqlalchemy.orm import Session

from db.bootstrap import database_exists, run_migrations
from db.session import create_db_engine, create_session_factory

from desktop.seed import seed_initial_data

_logger = logging.getLogger(__name__)


def bootstrap_database() -> None:
    """Migrate the app database and seed baseline data on first launch.

    On an existing database only migrations run (safe and idempotent). On a
    brand-new database the baseline payment methods, categories, and default
    person are seeded in a single committed transaction.

    Example:
        >>> bootstrap_database()  # doctest: +SKIP
    """
    is_new_database = not database_exists()
    run_migrations()
    # run_migrations() also backs up the file first when revisions are pending.
    _logger.info(
        "migrations and pre-migration backup handled by run_migrations; "
        "fresh_database=%s",
        is_new_database,
    )

    if is_new_database:
        _seed_new_database()


def _seed_new_database() -> None:
    """Seed baseline data in a committed transaction, always closing the session."""
    session = _open_session()
    try:
        seed_initial_data(session)
        session.commit()
        _logger.info("initial data seeded")
    finally:
        session.close()


def _open_session() -> Session:
    """Open a session bound to the app-directory database engine."""
    engine = create_db_engine()
    return create_session_factory(engine)()
