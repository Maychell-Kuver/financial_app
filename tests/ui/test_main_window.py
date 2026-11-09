"""Headless Qt tests for ui.windows.main_window.MainWindow.

MainWindow is the master-detail shell: a MonthSelector on top, a table bound to
``InstallmentListViewModel`` rows in the middle, and a bottom bar with the "Lançar
gasto" button. It takes an injected ``session_factory`` so the tests bind it to
the migrated engine, seed a couple of expenses (with installments), and assert
the table shows the
period's rows and reloads when the period changes.

Covers Requirement 9.1 (selector + table + action bar), 9.2 (reload on period
change) and 9.5 (defaults to current month/year), 10.1 (pt-BR button label).
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Expense, Installment

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.unit_of_work import unit_of_work
from ui.windows.main_window import MainWindow

from PySide6.QtWidgets import QDialog


def _ensure_person(session: Session, name: str) -> int:
    """Return the id of the person named ``name``, inserting it once.

    The shared references (person/category/payment method) are reused across
    seed calls because their names are UNIQUE; re-inserting them would violate
    the constraint. This is a setup helper, not an assertion.
    """
    repo = PersonRepository(session)
    for person_id, existing in repo.list_with_ids():
        if existing == name:
            return person_id
    return repo.add(name=name)


def _ensure_category(session: Session, name: str) -> int:
    """Return the id of the category named ``name``, inserting it once."""
    repo = CategoryRepository(session)
    for category_id, existing, _requires_debtor in repo.list_all():
        if existing == name:
            return category_id
    return repo.add(name=name, requires_debtor=False)


def _ensure_payment_method(session: Session, name: str, type: str) -> int:
    """Return the id of the payment method named ``name``, inserting it once."""
    repo = PaymentMethodRepository(session)
    for method_id, existing, _type in repo.list_all():
        if existing == name:
            return method_id
    return repo.add(name=name, type=type)


def _seed_expense_for(
    session_factory: sessionmaker[Session], *, name: str, ref_month: int, ref_year: int
) -> None:
    """Seed one expense plus its installment for a period.

    The FK prerequisites are shared across calls (looked up by name, inserted
    once) so seeding two expenses in the same database does not trip the UNIQUE
    constraints on person/category/payment-method names. An installment due on
    the 10th of the ref period is created so the installment-centric listing
    shows the row when that month is selected.
    """
    with unit_of_work(session_factory) as session:
        person_id = _ensure_person(session, "Alice")
        category_id = _ensure_category(session, "Mercado")
        payment_method_id = _ensure_payment_method(session, "Pix", "pix")
        expense = ExpenseRepository(session).add(
            Expense(
                name=name,
                total_amount=10_000,
                ref_month=ref_month,
                ref_year=ref_year,
                person_id=person_id,
                category_id=category_id,
                payment_method_id=payment_method_id,
                total_installments=1,
            )
        )
        InstallmentRepository(session).add(
            Installment(
                expense_id=expense.id,
                number=1,
                amount=10_000,
                due_date=date(ref_year, ref_month, 10),
            )
        )


def test_window_defaults_to_current_period(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """The window opens on the current month/year."""
    today = date.today()
    window = MainWindow(session_factory=session_factory)

    assert window.selector.selected_year() == today.year
    assert window.selector.selected_month() == today.month


def test_table_shows_rows_for_the_current_period(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """A seeded expense in the current period appears in the table."""
    today = date.today()
    _seed_expense_for(
        session_factory, name="Compra Atual", ref_month=today.month, ref_year=today.year
    )

    window = MainWindow(session_factory=session_factory)

    assert window.table.rowCount() == 1
    assert window.table.item(0, 0).text() == "Compra Atual"


def test_table_reloads_when_period_changes(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Changing the period reloads the table for the new period."""
    _seed_expense_for(
        session_factory, name="Compra Jan", ref_month=1, ref_year=2030
    )
    _seed_expense_for(
        session_factory, name="Compra Fev", ref_month=2, ref_year=2030
    )

    window = MainWindow(session_factory=session_factory)
    window.selector.year_spin.setValue(2030)
    window.selector.month_combo.setCurrentIndex(0)  # Janeiro

    assert window.table.rowCount() == 1
    assert window.table.item(0, 0).text() == "Compra Jan"

    window.selector.month_combo.setCurrentIndex(1)  # Fevereiro

    assert window.table.rowCount() == 1
    assert window.table.item(0, 0).text() == "Compra Fev"


def test_launch_button_exists_with_pt_br_label(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """The bottom bar carries the 'Lançar gasto' button."""
    window = MainWindow(session_factory=session_factory)

    assert window.launch_button.text() == "Lançar gasto"


class _RecordingDialogFactory:
    """A dialog_factory fake recording invocation and returning a canned stub.

    The window's ``_open_expense_dialog`` only needs a factory it can call to
    get an object exposing ``exec()``. This fake lets a test assert the button
    was wired (the factory ran) without opening a real modal dialog, which would
    block the offscreen run. The ``exec_result`` is what the stub's ``exec()``
    returns, so a test chooses Accepted or Rejected to drive the reload branch.
    """

    def __init__(self, exec_result: int) -> None:
        self.invoked = False
        self._exec_result = exec_result

    def __call__(self) -> "_DialogStub":
        self.invoked = True
        return _DialogStub(self._exec_result)


class _DialogStub:
    """A stand-in dialog whose ``exec()`` returns a preset QDialog code."""

    def __init__(self, exec_result: int) -> None:
        self._exec_result = exec_result

    def exec(self) -> int:
        return self._exec_result


class _AcceptAndSeedDialogFactory:
    """A dialog_factory fake that persists an expense then returns Accepted.

    It models a successful ExpenseDialog run: when the window calls it and runs
    ``exec()``, it writes one expense for the given period through the real
    repositories + unit of work (reusing the ``_ensure_*`` helpers for the FK
    prerequisites), then returns ``QDialog.DialogCode.Accepted`` so the window
    reloads the table — exactly the contract the real dialog honours.
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        name: str,
        ref_month: int,
        ref_year: int,
    ) -> None:
        self._session_factory = session_factory
        self._name = name
        self._ref_month = ref_month
        self._ref_year = ref_year

    def __call__(self) -> "_SeedingDialogStub":
        return _SeedingDialogStub(self._seed_and_accept)

    def _seed_and_accept(self) -> int:
        _seed_expense_for(
            self._session_factory,
            name=self._name,
            ref_month=self._ref_month,
            ref_year=self._ref_year,
        )
        return QDialog.DialogCode.Accepted


class _SeedingDialogStub:
    """A stand-in dialog whose ``exec()`` runs the seed-and-accept callback."""

    def __init__(self, on_exec: "object") -> None:
        self._on_exec = on_exec

    def exec(self) -> int:
        return self._on_exec()


def test_clicking_launch_opens_the_expense_dialog(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Clicking 'Lançar gasto' builds and runs an expense dialog (Req 9.3)."""
    factory = _RecordingDialogFactory(QDialog.DialogCode.Rejected)
    window = MainWindow(session_factory=session_factory, dialog_factory=factory)

    window.launch_button.click()

    assert factory.invoked


def test_dialog_accept_refreshes_the_table(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """A dialog that accepts reloads the table with the new expense (Req 9.4)."""
    today = date.today()
    factory = _AcceptAndSeedDialogFactory(
        session_factory,
        name="Compra via Dialog",
        ref_month=today.month,
        ref_year=today.year,
    )
    window = MainWindow(session_factory=session_factory, dialog_factory=factory)
    assert window.table.rowCount() == 0

    window.launch_button.click()

    assert window.table.rowCount() == 1
    assert window.table.item(0, 0).text() == "Compra via Dialog"
