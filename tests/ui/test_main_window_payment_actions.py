"""MainWindow: "Marcar como paga" / "Desfazer pagamento" on the expense table."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.creditor_support import payments_of, seed_debt
from ui.windows.main_window import MainWindow

SessionFactory = sessionmaker[Session]


def _window(session_factory: SessionFactory, month: int = 1) -> MainWindow:
    window = MainWindow(session_factory=session_factory)
    window.selector.year_spin.setValue(2037)
    window.selector.set_month(month)
    return window


def test_actions_have_the_expected_texts_and_are_in_the_context_menu(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = MainWindow(session_factory=session_factory)

    menu_actions = window._build_context_menu().actions()

    assert window.mark_paid_action.text() == "Marcar como paga"
    assert window.undo_paid_action.text() == "Desfazer pagamento"
    assert window.mark_paid_action in menu_actions
    assert window.undo_paid_action in menu_actions


def test_mark_paid_pays_the_selected_installment(
    qt_app: object, session_factory: SessionFactory
) -> None:
    [installment_id] = seed_debt(session_factory, months=(1,))
    window = _window(session_factory)

    window.table.selectRow(0)
    window.mark_paid_action.trigger()

    [payment] = payments_of(session_factory, installment_id)
    assert payment.amount == 30_000


def test_undo_removes_the_payment_of_the_selected_installment(
    qt_app: object, session_factory: SessionFactory
) -> None:
    [installment_id] = seed_debt(session_factory, months=(1,), paid_numbers=(1,))
    window = _window(session_factory)

    window.table.selectRow(0)
    window.undo_paid_action.trigger()

    assert payments_of(session_factory, installment_id) == []


def test_mark_paid_without_selection_does_nothing(
    qt_app: object, session_factory: SessionFactory
) -> None:
    [installment_id] = seed_debt(session_factory, months=(1,))
    window = _window(session_factory)

    window.table.clearSelection()
    window.mark_paid_action.trigger()

    assert payments_of(session_factory, installment_id) == []
