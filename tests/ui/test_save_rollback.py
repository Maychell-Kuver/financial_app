"""Integration tests for ExpenseFormViewModel.save under a persistence failure.

Validation guards the inputs the viewmodel can judge on its own, but a draft
can still pass validation and then violate a database constraint at
flush/commit (e.g. a foreign key that points at a row that does not exist).
When that happens inside the unit of work, the context manager rolls back and
re-raises; ``save`` must catch the persistence failure, leave the database
untouched (atomic rollback — no partial expense), and return
``SaveResult(ok=False, errors=[...])`` with a readable pt-BR message rather than
letting a raw exception / stack trace escape.

These tests exercise the real repositories against a migrated temp database
(fixture ``session_factory``). The failure is injected by selecting a split
debtor id that does NOT exist in the ``person`` table: ``debtor_id`` carries a
foreign key to ``person.id`` and SQLite foreign-key enforcement is on, so the
dangling sibling fails at commit.

Covers Requirement 7.4 (atomic persistence of the split siblings — all or
nothing) and Requirement 10.4 (a persistence error surfaces as a readable
message, no leaked stack trace).
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from tests.ui.person_support import seed_person

from ui.dto import ExpenseDraft, SaveResult
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel


def _seed_prerequisites(
    session_factory: sessionmaker[Session],
) -> tuple[int, int, int, int]:
    """Seed person / category / payment_method / one real debtor person.

    Returns (person_id, category_id, payment_method_id, real_debtor_id). Seeding
    runs in its own committed unit of work so the rows exist before the save.
    """
    with unit_of_work(session_factory) as session:
        person_repo = PersonRepository(session)
        owner_id = person_repo.add(name="Alice")
        category_id = CategoryRepository(session).add(
            name="Viagem", requires_debtor=True
        )
        payment_method_id = PaymentMethodRepository(session).add(name="Pix", type="pix")
    # The real split debtor must be an active DEBTOR (person-registration Req 7.7).
    real_debtor_id = seed_person(session_factory, "Bob", type="debtor")
    return owner_id, category_id, payment_method_id, real_debtor_id


def _dangling_debtor_id(session_factory: sessionmaker[Session]) -> int:
    """Return a person id that does NOT exist, so a FK on it fails at commit."""
    with unit_of_work(session_factory) as session:
        existing = PersonRepository(session).list_with_ids()
    return max((person_id for person_id, _name in existing), default=0) + 10_000


def _split_draft_with_bad_debtor(
    person_id: int,
    category_id: int,
    payment_method_id: int,
    debtor_ids: list[int],
) -> ExpenseDraft:
    """Build a split pix draft that passes validation but has a dangling debtor.

    The draft is valid as far as ``validate`` can tell (name, total, parcelas,
    ref_month, date and a non-empty debtor list are all fine); the failure only
    surfaces at commit, when the sibling for the non-existent debtor violates
    the ``debtor_id`` foreign key.
    """
    return ExpenseDraft(
        name="Airbnb Chalé",
        total_amount=10_000,
        ref_month=9,
        ref_year=2026,
        person_id=person_id,
        category_id=category_id,
        payment_method_id=payment_method_id,
        payment_method_type="pix",
        total_installments=1,
        purchase_date=date(2026, 9, 15),
        user_due_date=None,
        modality=None,
        debtor_id=None,
        split=True,
        split_debtor_ids=debtor_ids,
        card=None,
    )


def test_persistence_failure_returns_save_result_not_exception(
    session_factory: sessionmaker[Session],
) -> None:
    """A FK violation at commit yields SaveResult(ok=False) instead of raising."""
    person_id, category_id, pm_id, real_debtor_id = _seed_prerequisites(
        session_factory
    )
    bad_debtor_id = _dangling_debtor_id(session_factory)
    draft = _split_draft_with_bad_debtor(
        person_id, category_id, pm_id, [real_debtor_id, bad_debtor_id]
    )

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert isinstance(result, SaveResult)
    assert result.ok is False
    assert result.expense_id is None
    assert result.errors  # at least one readable message


def test_persistence_failure_message_is_a_readable_string(
    session_factory: sessionmaker[Session],
) -> None:
    """The reported error is a plain pt-BR string, not a leaked stack trace."""
    person_id, category_id, pm_id, real_debtor_id = _seed_prerequisites(
        session_factory
    )
    bad_debtor_id = _dangling_debtor_id(session_factory)
    draft = _split_draft_with_bad_debtor(
        person_id, category_id, pm_id, [real_debtor_id, bad_debtor_id]
    )

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert len(result.errors) == 1
    message = result.errors[0]
    assert isinstance(message, str)
    assert message.strip()
    # No leaked internals: a stack trace would carry a traceback header or the
    # exception class path; a user-facing message must not.
    assert "Traceback" not in message
    assert "sqlalchemy" not in message.lower()


def test_persistence_failure_rolls_back_everything(
    session_factory: sessionmaker[Session],
) -> None:
    """Nothing from the failed split is persisted: no Expense, no Installment."""
    person_id, category_id, pm_id, real_debtor_id = _seed_prerequisites(
        session_factory
    )
    bad_debtor_id = _dangling_debtor_id(session_factory)
    draft = _split_draft_with_bad_debtor(
        person_id, category_id, pm_id, [real_debtor_id, bad_debtor_id]
    )

    ExpenseFormViewModel(session_factory).save(draft)

    with unit_of_work(session_factory) as session:
        expenses = ExpenseRepository(session).list_by_period(2026, 9)
        assert expenses == []
        # No orphan installments either (none can exist without an expense).
        inst_repo = InstallmentRepository(session)
        assert inst_repo.list_by_expense(1) == []
