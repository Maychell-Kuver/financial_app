"""Tests for ui.unit_of_work.unit_of_work — the ui transactional boundary.

The ui layer owns the commit: viewmodels receive a ``session_factory`` and run
their persistence inside a ``unit_of_work`` block. The context manager must
commit on a clean exit, roll back and re-raise when the block fails, and always
close the session. The tests seed through the real ``PersonRepository`` (whose
``add`` only flushes, never commits) so a row persists only if the unit of work
commits it.

Covers Requirements 6.4 (atomic persistence boundary owned by the ui) and 6.3
(any exception inside the block rolls back, leaving nothing partial).
"""

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import PersonRepository

from ui.unit_of_work import unit_of_work


class UnitOfWorkError(Exception):
    """Raised inside a unit_of_work block to exercise the rollback path."""


# ---------------------------------------------------------------------------
# commit on the happy path
# ---------------------------------------------------------------------------


def test_clean_exit_commits_so_a_new_session_sees_the_row(
    session_factory: sessionmaker[Session],
) -> None:
    """A clean exit commits: a brand-new session reads the inserted person."""
    with unit_of_work(session_factory) as session:
        PersonRepository(session).add(name="Alice")

    verifier = session_factory()
    try:
        assert PersonRepository(verifier).list_all() == ["Alice"]
    finally:
        verifier.close()


# ---------------------------------------------------------------------------
# rollback when the block raises
# ---------------------------------------------------------------------------


def test_exception_rolls_back_and_propagates(
    session_factory: sessionmaker[Session],
) -> None:
    """An exception rolls back the insert and propagates out of the block."""
    try:
        with unit_of_work(session_factory) as session:
            PersonRepository(session).add(name="Bob")
            raise UnitOfWorkError("boom")
    except UnitOfWorkError:
        propagated = True
    else:
        propagated = False

    assert propagated, "the exception raised inside the block must propagate"

    verifier = session_factory()
    try:
        assert PersonRepository(verifier).list_all() == []
    finally:
        verifier.close()


# ---------------------------------------------------------------------------
# the session is always closed
# ---------------------------------------------------------------------------


def test_session_is_closed_after_clean_exit(
    session_factory: sessionmaker[Session],
) -> None:
    """The yielded session has no active transaction once the block exits."""
    with unit_of_work(session_factory) as session:
        PersonRepository(session).add(name="Carol")

    assert session.in_transaction() is False


def test_session_is_closed_after_exception(
    session_factory: sessionmaker[Session],
) -> None:
    """The session is closed even when the block raises."""
    captured: Session | None = None
    try:
        with unit_of_work(session_factory) as session:
            captured = session
            PersonRepository(session).add(name="Dave")
            raise UnitOfWorkError("boom")
    except UnitOfWorkError:
        pass

    assert captured is not None
    assert captured.in_transaction() is False
