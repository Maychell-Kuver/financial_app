"""Shared test helpers for the person-registration suite (test code only).

Reset, seed and snapshot helpers shared by the validation, management and UI
tests (same role as ``card_support``). The module only imports symbols that
already exist in production at module level, so it imports cleanly during the
RED phase. Anything that depends on new production code (``Person``,
``add_person``, ``PersonFormValues``) is imported lazily inside
the function that needs it, so a missing implementation fails the test at call
time with ImportError/AttributeError (the right reason), not at collection.

Stable API (other test modules import these names):
    reset_person_tables(session_factory)
    seed_person(session_factory, name, type="member", ...) -> int  # also "debtor"/"both"
    seed_expense_for_person(session_factory, owner_id, name, debtor_id) -> int
    take_person_snapshot(session_factory) -> PersonSnapshot
    make_form_values(name, type="member", ...) -> PersonFormValues
    InducedFailure(session_factory, event, table)  # context manager (fake)

Example:
    >>> reset_person_tables(session_factory)
    >>> person_id = seed_person(session_factory, "Ana", type="debtor")
    >>> seed_expense_for_person(session_factory, person_id)
    >>> take_person_snapshot(session_factory).expense_rows[0][0]
    1
"""

from dataclasses import dataclass
from types import TracebackType

from sqlalchemy import delete, text
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Expense

from db.models import Expense as ExpenseModel
from db.models import Installment as InstallmentModel
from db.models import Payment as PaymentModel
from db.models import Person as PersonModel
from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    PaymentMethodRepository,
)

from ui.unit_of_work import unit_of_work

SessionFactory = sessionmaker[Session]

SUPPORT_CATEGORY_NAME = "Categoria de apoio (pessoas)"
SUPPORT_METHOD_NAME = "Dinheiro de apoio (pessoas)"

Row = tuple[object, ...]


@dataclass(frozen=True)
class PersonSnapshot:
    """Observable state used to prove people and expenses were (not) changed.

    Rows come from raw SQL (``SELECT *``), so the snapshot works both before
    and after migration 005 and never depends on new ORM attributes.
    """

    person_rows: list[Row]
    expense_rows: list[Row]
    installment_rows: list[Row]


def reset_person_tables(session_factory: SessionFactory) -> None:
    """Empty payment, installment, expense and person (setup, not an assertion).

    Hypothesis reuses function-scoped fixtures across examples, so each example
    starts here. Dependent rows go first to satisfy foreign keys.
    """
    with unit_of_work(session_factory) as session:
        for model in (PaymentModel, InstallmentModel, ExpenseModel, PersonModel):
            session.execute(delete(model))

_ROLES: dict[str, tuple[bool, bool]] = {
    "member": (True, False),
    "debtor": (False, True),
    "both": (True, True),
}


def roles_of(kind: str) -> tuple[bool, bool]:
    """Return (can_own, can_be_debtor) for a setup shortcut name.

    Example:
        >>> roles_of("both")
        (True, True)
    """
    return _ROLES[kind]


def _resolve_roles(kind: str, can_own: bool | None, can_be_debtor: bool | None) -> tuple[bool, bool]:
    """Explicit flags win over the setup shortcut `kind` (None = use shortcut)."""
    default_own, default_debtor = roles_of(kind)
    return (
        default_own if can_own is None else can_own,
        default_debtor if can_be_debtor is None else can_be_debtor,
    )


def seed_person(
    session_factory: SessionFactory,
    name: str,
    type: str = "member",
    gross_salary: int = 0,
    salary_deductions: int = 0,
    is_tither: bool = False,
    is_offerer: bool = False,
    offering_percent: int = 0,
    active: bool = True,
    can_own: bool | None = None,
    can_be_debtor: bool | None = None,
) -> int:
    """Insert a person through ``PersonRepository.add_person``; return its id.

    ``type`` is the raw string 'member' or 'debtor'; money is in centavos.
    """
    from core.domain import Person
    from db.repositories import PersonRepository

    can_own, can_be_debtor = _resolve_roles(type, can_own, can_be_debtor)

    person = Person(
        id=None,
        name=name,
        can_own=can_own,
        can_be_debtor=can_be_debtor,
        gross_salary=gross_salary,
        salary_deductions=salary_deductions,
        is_tither=is_tither,
        is_offerer=is_offerer,
        offering_percent=offering_percent,
        active=active,
    )
    with unit_of_work(session_factory) as session:
        return PersonRepository(session).add_person(person)


def _ensure_support_refs(session_factory: SessionFactory) -> tuple[int, int]:
    """Return (category_id, payment_method_id), creating them only once."""
    with unit_of_work(session_factory) as session:
        categories = {n: i for i, n, _ in CategoryRepository(session).list_all()}
        category_id = categories.get(SUPPORT_CATEGORY_NAME)
        if category_id is None:
            category_id = CategoryRepository(session).add(
                name=SUPPORT_CATEGORY_NAME, requires_debtor=False
            )
        methods = {n: i for i, n, _ in PaymentMethodRepository(session).list_all()}
        method_id = methods.get(SUPPORT_METHOD_NAME)
        if method_id is None:
            method_id = PaymentMethodRepository(session).add(
                name=SUPPORT_METHOD_NAME, type="cash"
            )
    return category_id, method_id


def seed_expense_for_person(
    session_factory: SessionFactory,
    owner_id: int,
    name: str = "Compra",
    debtor_id: int | None = None,
) -> int:
    """Insert one expense owned by ``owner_id`` (optional debtor); return its id."""
    category_id, method_id = _ensure_support_refs(session_factory)
    with unit_of_work(session_factory) as session:
        saved = ExpenseRepository(session).add(
            Expense(
                name=name,
                total_amount=10_000,
                ref_month=1,
                ref_year=2026,
                person_id=owner_id,
                debtor_id=debtor_id,
                category_id=category_id,
                payment_method_id=method_id,
                total_installments=1,
            )
        )
        return saved.id


def _select_rows(session: Session, table: str) -> list[Row]:
    result = session.execute(text(f"SELECT * FROM {table} ORDER BY id"))  # noqa: S608
    return [tuple(row) for row in result]


def take_person_snapshot(session_factory: SessionFactory) -> PersonSnapshot:
    """Capture every person, expense and installment row (ordered by id)."""
    with unit_of_work(session_factory) as session:
        return PersonSnapshot(
            person_rows=_select_rows(session, "person"),
            expense_rows=_select_rows(session, "expense"),
            installment_rows=_select_rows(session, "installment"),
        )


def make_form_values(
    name: str = "Ana",
    type: str = "member",
    gross_salary_text: str = "0,00",
    salary_deductions_text: str = "0,00",
    is_tither: bool = False,
    is_offerer: bool = False,
    offering_percent_text: str = "0",
    can_own: bool | None = None,
    can_be_debtor: bool | None = None,
) -> "object":
    """Build a ``ui.dto.PersonFormValues`` (imported lazily; new in this feature)."""
    from ui.dto import PersonFormValues

    can_own, can_be_debtor = _resolve_roles(type, can_own, can_be_debtor)
    return PersonFormValues(
        name=name,
        can_own=can_own,
        can_be_debtor=can_be_debtor,
        gross_salary_text=gross_salary_text,
        salary_deductions_text=salary_deductions_text,
        is_tither=is_tither,
        is_offerer=is_offerer,
        offering_percent_text=offering_percent_text,
    )


class InducedFailure:
    """Named fake: makes every ``event`` on ``table`` abort while active.

    Installs a SQLite trigger (test setup only) and always drops it on exit,
    so the viewmodel's rollback path can be exercised against a real database.

    Example:
        >>> with InducedFailure(session_factory, "UPDATE", "person"):
        ...     result = vm.deactivate(person_id)
    """

    _TRIGGER = "fail_person_test"

    def __init__(self, session_factory: SessionFactory, event: str, table: str) -> None:
        self._session_factory = session_factory
        self._event = event
        self._table = table

    def __enter__(self) -> "InducedFailure":
        self._run(
            f"CREATE TRIGGER {self._TRIGGER} BEFORE {self._event} ON {self._table} "
            "BEGIN SELECT RAISE(ABORT, 'induced failure'); END"
        )
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._run(f"DROP TRIGGER IF EXISTS {self._TRIGGER}")

    def _run(self, statement: str) -> None:
        with unit_of_work(self._session_factory) as session:
            session.execute(text(statement))
