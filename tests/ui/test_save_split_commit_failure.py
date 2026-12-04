"""Atomicity of a split save when the database aborts mid-write.

``test_save_rollback.py`` used a dangling debtor id to reach a commit-time FK
failure; validation now rejects that earlier (active-debtor check). These tests
keep the persistence-failure path covered with a VALID owner and VALID debtors:
a SQLite trigger aborts the insert of the 1st or 2nd sibling expense (or its
installment) and ``save`` must return ``ok=False`` with a pt-BR message while
nothing at all is persisted (Requirements 7.4 and 10.4).
"""

from types import TracebackType

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import (
    InducedFailure,
    take_person_snapshot,
)
from tests.ui.test_save_split import _seed_split_prerequisites, _split_pix_draft

from ui.dto import SaveResult
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel


class NthInsertFailure(InducedFailure):
    """Named fake: aborts INSERTs on ``table`` once ``already_inserted`` rows exist.

    ``already_inserted=0`` aborts the very first insert; ``1`` lets the first
    sibling's row in and aborts the second. Rows from the same (uncommitted)
    transaction are visible to the trigger, so this targets the Nth sibling.
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        table: str,
        already_inserted: int,
    ) -> None:
        super().__init__(session_factory, "INSERT", table)
        self._already_inserted = already_inserted

    def __enter__(self) -> "NthInsertFailure":
        self._run(
            f"CREATE TRIGGER {self._TRIGGER} BEFORE INSERT ON {self._table} "
            f"WHEN (SELECT COUNT(*) FROM {self._table}) >= {self._already_inserted} "
            "BEGIN SELECT RAISE(ABORT, 'induced failure'); END"
        )
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        super().__exit__(exc_type, exc, tb)


def _save_with_failure(
    session_factory: sessionmaker[Session], table: str, already_inserted: int
) -> SaveResult:
    """Save a valid 2-debtor split while the Nth insert on ``table`` aborts."""
    owner_id, category_id, pm_id, debtor_ids = _seed_split_prerequisites(
        session_factory
    )
    draft = _split_pix_draft(owner_id, category_id, pm_id, debtor_ids)
    with NthInsertFailure(session_factory, table, already_inserted):
        return ExpenseFormViewModel(session_factory).save(draft)


def _assert_user_facing_failure(result: SaveResult) -> None:
    assert result.ok is False
    assert result.expense_id is None
    assert len(result.errors) == 1
    message = result.errors[0]
    assert message.strip()
    assert "Traceback" not in message
    assert "induced failure" not in message
    assert "sqlalchemy" not in message.lower()
    assert "INSERT" not in message


def _assert_nothing_persisted(session_factory: sessionmaker[Session]) -> None:
    snapshot = take_person_snapshot(session_factory)
    assert snapshot.expense_rows == []
    assert snapshot.installment_rows == []


def test_abort_on_second_sibling_expense_persists_nothing(
    session_factory: sessionmaker[Session],
) -> None:
    """1st sibling expense is written, 2nd aborts: no partial siblings remain."""
    result = _save_with_failure(session_factory, "expense", already_inserted=1)

    _assert_user_facing_failure(result)
    _assert_nothing_persisted(session_factory)


def test_abort_on_first_sibling_expense_persists_nothing(
    session_factory: sessionmaker[Session],
) -> None:
    """The very first sibling expense insert aborts: nothing is persisted."""
    result = _save_with_failure(session_factory, "expense", already_inserted=0)

    _assert_user_facing_failure(result)
    _assert_nothing_persisted(session_factory)


def test_abort_on_second_sibling_installment_persists_nothing(
    session_factory: sessionmaker[Session],
) -> None:
    """Sibling 1 fully written, sibling 2's installment aborts: all rolled back."""
    result = _save_with_failure(session_factory, "installment", already_inserted=1)

    _assert_user_facing_failure(result)
    _assert_nothing_persisted(session_factory)


def test_abort_on_first_sibling_installment_persists_nothing(
    session_factory: sessionmaker[Session],
) -> None:
    """The first installment insert aborts after its expense row: rolled back."""
    result = _save_with_failure(session_factory, "installment", already_inserted=0)

    _assert_user_facing_failure(result)
    _assert_nothing_persisted(session_factory)


def test_failure_trigger_is_removed_and_a_retry_succeeds(
    session_factory: sessionmaker[Session],
) -> None:
    """After the induced failure the same draft saves cleanly (3 siblings)."""
    owner_id, category_id, pm_id, debtor_ids = _seed_split_prerequisites(
        session_factory
    )
    draft = _split_pix_draft(owner_id, category_id, pm_id, debtor_ids)
    with NthInsertFailure(session_factory, "expense", 1):
        assert ExpenseFormViewModel(session_factory).save(draft).ok is False

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert result.ok is True
    with unit_of_work(session_factory) as session:
        count = session.execute(text("SELECT COUNT(*) FROM expense")).scalar_one()
    assert count == 3
