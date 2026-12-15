"""PaymentActionBar: the two status buttons shown above the expenses table."""

from PySide6.QtGui import QAction

from ui.widgets.payment_action_bar import PaymentActionBar


class ActionSpy:
    """Named fake slot: counts how often an action fired."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> None:
        self.calls += 1


def _bar() -> tuple[PaymentActionBar, QAction, QAction]:
    mark = QAction("Marcar como paga")
    undo = QAction("Desfazer pagamento")
    return PaymentActionBar(mark, undo), mark, undo


def test_buttons_show_the_action_texts(qt_app: object) -> None:
    bar, _, _ = _bar()

    assert bar.mark_paid_button.text() == "Marcar como paga"
    assert bar.undo_paid_button.text() == "Desfazer pagamento"


def test_buttons_follow_the_enabled_state_of_their_actions(qt_app: object) -> None:
    bar, mark, undo = _bar()

    mark.setEnabled(False)
    undo.setEnabled(False)

    assert not bar.mark_paid_button.isEnabled()
    assert not bar.undo_paid_button.isEnabled()


def test_clicking_a_button_triggers_its_action(qt_app: object) -> None:
    bar, mark, undo = _bar()
    marked, undone = ActionSpy(), ActionSpy()
    mark.triggered.connect(marked)
    undo.triggered.connect(undone)

    bar.mark_paid_button.click()
    bar.undo_paid_button.click()

    assert (marked.calls, undone.calls) == (1, 1)
