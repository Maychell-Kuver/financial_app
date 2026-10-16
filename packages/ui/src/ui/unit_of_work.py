"""Transactional boundary for the ui layer.

The ui owns the commit: viewmodels receive a ``session_factory`` by injection
and run their persistence inside ``unit_of_work``. The context manager opens a
session, commits on a clean exit, rolls back and re-raises on any exception,
and always closes the session. It depends only on sqlalchemy + stdlib — the
factory is injected (``desktop`` passes the one from ``db.session``; tests pass
the one bound to the migrated engine), so this module never imports
``db.session`` nor constructs engines.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session, sessionmaker


@contextmanager
def unit_of_work(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """Yield a session that commits on success and rolls back on failure.

    Example:
        >>> with unit_of_work(session_factory) as session:
        ...     ExpenseRepository(session).add(expense)  # committed on exit
    """
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
