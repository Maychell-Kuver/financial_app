"""ExpenseDialog in edit mode: prefill, locked fields and the save questions."""

from collections.abc import Callable

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.edit_support import (  # noqa: F401  (refs is a fixture)
    create_expense,
    installment_amounts,
    installment_ids,
    refs,
    stored_expense,
)
from ui.windows.expense_dialog import ExpenseDialog

SessionFactory = sessionmaker[Session]


class PromptRecorder:
    """Named fake for the three prompts; records calls and returns canned answers."""

    def __init__(
        self,
        *,
        confirm: bool = True,
        scope: str | None = "only_this",
    ) -> None:
        self._confirm = confirm
        self._scope = scope
        self.calls: list[str] = []
        self.confirm_totals: list[int] = []
        self.skipped: list[list[int]] = []

    def confirm_all(self, total_installments: int) -> bool:
        self.calls.append("confirm_all")
        self.confirm_totals.append(total_installments)
        return self._confirm

    def ask_scope(self) -> str | None:
        self.calls.append("ask_scope")
        return self._scope

    def notify_skipped(self, numbers: list[int]) -> None:
        self.calls.append("notify_skipped")
        self.skipped.append(numbers)


def _open(
    session_factory: SessionFactory,
    installment_id: int,
    prompts: PromptRecorder | None = None,
) -> ExpenseDialog:
    prompts = prompts or PromptRecorder()
    return ExpenseDialog(
        session_factory,
        installment_id=installment_id,
        confirm_all=prompts.confirm_all,
        ask_scope=prompts.ask_scope,
        notify_skipped=prompts.notify_skipped,
    )


def _plan_dialog(
    session_factory: SessionFactory,
    refs: dict[str, int],
    prompts: PromptRecorder | None = None,
) -> tuple[ExpenseDialog, int, list[int]]:
    expense_id = create_expense(session_factory, refs, "boleto", installments=3)
    ids = installment_ids(session_factory, expense_id)
    return _open(session_factory, ids[1], prompts), expense_id, ids


def test_edit_mode_prefills_the_form_from_the_clicked_installment(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    dialog, _, _ = _plan_dialog(session_factory, refs)

    assert dialog.name_edit.text() == "Compra"
    assert dialog.amount_edit.text() == "30,00"
    assert dialog.due_date_edit.text() == "20/12/2026"
    assert dialog.payment_method_combo.currentData() == refs["boleto"]
    assert dialog.person_combo.currentData() == refs["person_id"]
    assert dialog.category_combo.currentData() == refs["category_id"]


def test_plan_fields_stay_locked_even_after_a_refresh(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    dialog, _, _ = _plan_dialog(session_factory, refs)

    dialog.refresh_visibility()

    assert dialog.installments_spin.value() == 3
    assert not dialog.installments_spin.isEnabled()
    assert not dialog.current_installment_spin.isEnabled()
    assert not dialog.recurring_combo.isEnabled()
    assert not dialog.value_type_combo.isEnabled()


def test_unique_expense_saves_without_any_question(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")
    prompts = PromptRecorder()
    dialog = _open(session_factory, installment_ids(session_factory, expense_id)[0], prompts)

    dialog.name_edit.setText("Renomeada")
    dialog.amount_edit.setText("120,00")
    dialog.on_accept()

    assert prompts.calls == []
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert stored_expense(session_factory, expense_id).name == "Renomeada"
    assert installment_amounts(session_factory, expense_id) == [12_000]


def test_no_change_saves_without_any_question(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    prompts = PromptRecorder()
    dialog, _, _ = _plan_dialog(session_factory, refs, prompts)

    dialog.on_accept()

    assert prompts.calls == []
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_plan_expense_field_change_asks_to_apply_to_all_installments(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    prompts = PromptRecorder(confirm=True)
    dialog, expense_id, _ = _plan_dialog(session_factory, refs, prompts)

    dialog.name_edit.setText("Geladeira")
    dialog.on_accept()

    assert prompts.calls == ["confirm_all"]
    assert prompts.confirm_totals == [3]
    assert stored_expense(session_factory, expense_id).name == "Geladeira"
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_declining_the_confirmation_saves_nothing(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    prompts = PromptRecorder(confirm=False)
    dialog, expense_id, _ = _plan_dialog(session_factory, refs, prompts)

    dialog.name_edit.setText("Geladeira")
    dialog.on_accept()

    assert stored_expense(session_factory, expense_id).name == "Compra"
    assert dialog.result() != QDialog.DialogCode.Accepted


def test_plan_amount_change_asks_the_scope_and_applies_it(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    prompts = PromptRecorder(scope="this_and_following")
    dialog, expense_id, _ = _plan_dialog(session_factory, refs, prompts)

    dialog.amount_edit.setText("40,00")
    dialog.on_accept()

    assert prompts.calls == ["ask_scope"]
    assert installment_amounts(session_factory, expense_id) == [3_000, 4_000, 4_000]


def test_only_this_scope_changes_one_installment(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    prompts = PromptRecorder(scope="only_this")
    dialog, expense_id, _ = _plan_dialog(session_factory, refs, prompts)

    dialog.amount_edit.setText("40,00")
    dialog.on_accept()

    assert installment_amounts(session_factory, expense_id) == [3_000, 4_000, 3_000]


def test_cancelling_the_scope_saves_nothing(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    prompts = PromptRecorder(scope=None)
    dialog, expense_id, _ = _plan_dialog(session_factory, refs, prompts)

    dialog.amount_edit.setText("40,00")
    dialog.on_accept()

    assert installment_amounts(session_factory, expense_id) == [3_000, 3_000, 3_000]
    assert dialog.result() != QDialog.DialogCode.Accepted


def test_both_kinds_of_change_ask_the_confirmation_then_the_scope(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    prompts = PromptRecorder(scope="this_and_following")
    dialog, expense_id, _ = _plan_dialog(session_factory, refs, prompts)

    dialog.name_edit.setText("Geladeira")
    dialog.amount_edit.setText("40,00")
    dialog.on_accept()

    assert prompts.calls == ["confirm_all", "ask_scope"]
    assert stored_expense(session_factory, expense_id).name == "Geladeira"
    assert installment_amounts(session_factory, expense_id) == [3_000, 4_000, 4_000]


def test_declining_the_confirmation_skips_the_scope_question(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    prompts = PromptRecorder(confirm=False)
    dialog, expense_id, _ = _plan_dialog(session_factory, refs, prompts)

    dialog.name_edit.setText("Geladeira")
    dialog.amount_edit.setText("40,00")
    dialog.on_accept()

    assert prompts.calls == ["confirm_all"]
    assert installment_amounts(session_factory, expense_id) == [3_000, 3_000, 3_000]


def test_invalid_input_shows_the_error_and_asks_nothing(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    prompts = PromptRecorder()
    dialog, expense_id, _ = _plan_dialog(session_factory, refs, prompts)

    dialog.name_edit.setText("  ")
    dialog.on_accept()

    assert "Nome" in dialog.error_label.text()
    assert stored_expense(session_factory, expense_id).name == "Compra"


def test_skipped_protected_installments_are_reported_after_saving(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    from core.domain import Payment
    from datetime import date
    from db.repositories import PaymentRepository
    from ui.unit_of_work import unit_of_work

    prompts = PromptRecorder(scope="this_and_following")
    dialog, _, ids = _plan_dialog(session_factory, refs, prompts)
    with unit_of_work(session_factory) as session:
        PaymentRepository(session).add(
            Payment(installment_id=ids[2], date=date(2027, 1, 20), amount=3_000)
        )

    dialog.amount_edit.setText("40,00")
    dialog.on_accept()

    assert prompts.skipped == [[3]]


def _click(label: str, seen: list[str]) -> Callable[[], None]:
    def act() -> None:
        modal = QApplication.activeModalWidget()
        assert isinstance(modal, QMessageBox)
        seen.append(modal.text())
        buttons = [b for b in modal.findChildren(QPushButton) if b.text() == label]
        assert buttons, f"no button {label!r}; got {[b.text() for b in modal.findChildren(QPushButton)]}"
        buttons[0].click()

    return act


def test_default_confirmation_box_offers_confirm_and_cancel(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto", installments=3)
    ids = installment_ids(session_factory, expense_id)
    dialog = ExpenseDialog(session_factory, installment_id=ids[1])
    seen: list[str] = []

    dialog.name_edit.setText("Geladeira")
    QTimer.singleShot(0, _click("Confirmar", seen))
    dialog.on_accept()

    assert "3" in seen[0] and "parcelas" in seen[0]
    assert stored_expense(session_factory, expense_id).name == "Geladeira"


def test_default_scope_box_offers_the_three_choices(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto", installments=3)
    ids = installment_ids(session_factory, expense_id)
    dialog = ExpenseDialog(session_factory, installment_id=ids[1])
    seen: list[str] = []

    dialog.amount_edit.setText("40,00")
    QTimer.singleShot(0, _click("Esta e as seguintes", seen))
    dialog.on_accept()

    assert installment_amounts(session_factory, expense_id) == [3_000, 4_000, 4_000]


def test_default_scope_box_cancel_saves_nothing(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto", installments=3)
    ids = installment_ids(session_factory, expense_id)
    dialog = ExpenseDialog(session_factory, installment_id=ids[1])

    dialog.amount_edit.setText("40,00")
    QTimer.singleShot(0, _click("Cancelar", []))
    dialog.on_accept()

    assert installment_amounts(session_factory, expense_id) == [3_000, 3_000, 3_000]
