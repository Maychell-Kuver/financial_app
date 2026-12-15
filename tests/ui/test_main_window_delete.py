"""MainWindow: delete an expense from the table (context menu and Delete key)."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.delete_support import (
    add_manual_payment,
    counts,
    failing_expense_delete,
    recurring_installment_ids,
    save_recurring_boleto,
)
from tests.ui.edit_support import (  # noqa: F401  (refs is a fixture)
    create_expense,
    installment_ids,
    refs,
)
from ui.windows.main_window import MainWindow

SessionFactory = sessionmaker[Session]


class FakeDeletePrompts:
    """Named fake of the delete message boxes: scripted answers, recorded calls."""

    def __init__(
        self,
        scope: str | None = "only_this",
        confirm: bool = True,
        confirm_paid: bool = True,
    ) -> None:
        self._scope = scope
        self._confirm = confirm
        self._confirm_paid = confirm_paid
        self.calls: list[tuple[str, object]] = []

    def ask_scope(self, kind: str, parts: int) -> str | None:
        self.calls.append(("ask_scope", (kind, parts)))
        return self._scope

    def confirm(self, parts: int) -> bool:
        self.calls.append(("confirm", parts))
        return self._confirm

    def confirm_paid(self, paid_installments: int) -> bool:
        self.calls.append(("confirm_paid", paid_installments))
        return self._confirm_paid

    def show_errors(self, errors: list[str]) -> None:
        self.calls.append(("show_errors", tuple(errors)))

    @property
    def names(self) -> list[str]:
        return [name for name, _ in self.calls]


def _window(
    session_factory: SessionFactory, prompts: FakeDeletePrompts, month: int = 11
) -> MainWindow:
    window = MainWindow(session_factory=session_factory, delete_prompts=prompts)
    window.selector.year_spin.setValue(2026)
    window.selector.set_month(month)
    return window


def _delete_row(window: MainWindow, row: int = 0) -> None:
    window.table.selectRow(row)
    window.delete_action.trigger()


def test_delete_action_is_the_delete_key_on_the_table(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = MainWindow(session_factory=session_factory)

    assert window.delete_action.text() == "Apagar gasto"
    assert window.delete_action.shortcut() == QKeySequence(Qt.Key.Key_Delete)
    assert window.delete_action.shortcutContext() == Qt.ShortcutContext.WidgetShortcut
    assert window.delete_action in window.table.actions()


def test_context_menu_offers_apagar_gasto(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = MainWindow(session_factory=session_factory)

    menu = window._build_context_menu()

    assert window.table.contextMenuPolicy() == Qt.ContextMenuPolicy.CustomContextMenu
    # The payment actions joined the menu (feature: debt to a person); the
    # empty text is the separator above "Apagar gasto".
    assert [action.text() for action in menu.actions()] == [
        "Marcar como paga",
        "Desfazer pagamento",
        "",
        "Apagar gasto",
    ]


def test_without_a_selected_row_nothing_is_asked(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    create_expense(session_factory, refs, "boleto")
    prompts = FakeDeletePrompts()
    window = _window(session_factory, prompts)
    window.table.clearSelection()
    window.table.setCurrentCell(-1, -1)

    window.delete_action.trigger()

    assert prompts.calls == []
    assert counts(session_factory)[0] == 1


def test_a_single_expense_asks_for_confirmation_and_disappears(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    create_expense(session_factory, refs, "boleto")
    prompts = FakeDeletePrompts()
    window = _window(session_factory, prompts)
    assert window.table.rowCount() == 1

    _delete_row(window)

    assert prompts.calls == [("confirm", 1)]
    assert window.table.rowCount() == 0
    assert counts(session_factory) == (0, 0, 0)


def test_refusing_the_confirmation_writes_nothing(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    create_expense(session_factory, refs, "boleto")
    window = _window(session_factory, FakeDeletePrompts(confirm=False))

    _delete_row(window)

    assert window.table.rowCount() == 1
    assert counts(session_factory)[0] == 1


def test_a_plan_asks_the_scope_before_deleting(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    create_expense(session_factory, refs, "boleto", installments=3, total=30_000)
    prompts = FakeDeletePrompts(scope="all")
    window = _window(session_factory, prompts)

    _delete_row(window)

    assert prompts.names == ["ask_scope"]
    assert prompts.calls[0][1] == ("plan", 1)
    assert counts(session_factory) == (0, 0, 0)
    assert window.table.rowCount() == 0


def test_cancelling_the_scope_writes_nothing(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    create_expense(session_factory, refs, "boleto", installments=3, total=30_000)
    window = _window(session_factory, FakeDeletePrompts(scope=None))

    _delete_row(window)

    assert counts(session_factory)[:2] == (1, 3)
    assert window.table.rowCount() == 1


def test_only_this_keeps_the_rest_of_the_plan(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(
        session_factory, refs, "boleto", installments=3, total=30_000
    )
    window = _window(session_factory, FakeDeletePrompts(scope="only_this"))

    _delete_row(window)

    assert len(installment_ids(session_factory, expense_id)) == 2
    assert window.table.rowCount() == 0  # November's installment is gone


def test_recurring_series_asks_the_scope_and_deletes_the_following_months(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    save_recurring_boleto(session_factory, refs)
    prompts = FakeDeletePrompts(scope="this_and_following")
    window = _window(session_factory, prompts, month=12)

    _delete_row(window)

    assert prompts.calls[0] == ("ask_scope", ("recurring", 1))
    assert len(recurring_installment_ids(session_factory)) == 1


def test_a_manual_payment_asks_an_extra_confirmation(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")
    add_manual_payment(session_factory, installment_ids(session_factory, expense_id)[0])
    prompts = FakeDeletePrompts(confirm_paid=True)
    window = _window(session_factory, prompts)

    _delete_row(window)

    assert prompts.calls == [("confirm", 1), ("confirm_paid", 1)]
    assert counts(session_factory) == (0, 0, 0)


def test_refusing_the_payment_warning_keeps_everything(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")
    add_manual_payment(session_factory, installment_ids(session_factory, expense_id)[0])
    window = _window(session_factory, FakeDeletePrompts(confirm_paid=False))

    _delete_row(window)

    assert counts(session_factory) == (1, 1, 1)
    assert window.table.rowCount() == 1


def test_a_database_failure_is_shown_and_keeps_the_table(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    create_expense(session_factory, refs, "boleto")
    prompts = FakeDeletePrompts()
    window = _window(session_factory, prompts)

    with failing_expense_delete(session_factory):
        _delete_row(window)

    assert prompts.names == ["confirm", "show_errors"]
    assert window.table.rowCount() == 1
    assert counts(session_factory)[0] == 1
