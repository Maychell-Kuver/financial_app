"""ExpenseDialog: the "Rateio" checkbox, participant list, preview and save."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QListWidget
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.rateio_support import expenses_of, seed_rateio_refs
from ui.viewmodels.expense_form import compute_visibility
from ui.windows.expense_dialog import ExpenseDialog

SessionFactory = sessionmaker[Session]
_ID_ROLE = Qt.ItemDataRole.UserRole


def _participants(split_list: QListWidget) -> dict[int, Qt.CheckState]:
    items = [split_list.item(row) for row in range(split_list.count())]
    return {item.data(_ID_ROLE): item.checkState() for item in items}


def _set_checked(dialog: ExpenseDialog, person_id: int, checked: bool) -> None:
    state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
    for row in range(dialog.split_list.count()):
        item = dialog.split_list.item(row)
        if item.data(_ID_ROLE) == person_id:
            item.setCheckState(state)


def _fill_bill(dialog: ExpenseDialog, amount: str = "90,00") -> None:
    dialog.name_edit.setText("Conta de luz")
    dialog.amount_edit.setText(amount)
    dialog.purchase_date_edit.setText("10/12/2026")


def _select_by_data(combo: object, value: int) -> None:
    index = combo.findData(value)
    assert index >= 0
    combo.setCurrentIndex(index)


def _dialog(session_factory: SessionFactory) -> tuple[ExpenseDialog, dict[str, int]]:
    refs = seed_rateio_refs(session_factory)
    dialog = ExpenseDialog(session_factory=session_factory)
    _select_by_data(dialog.payment_method_combo, refs["pix"])
    return dialog, refs


def test_visibility_flag_hides_split_when_recurring_or_editing() -> None:
    assert compute_visibility("pix", False).show_split is True
    assert compute_visibility("pix", False, recurring=True).show_split is False
    assert compute_visibility("pix", False, editing=True).show_split is False


def test_participant_list_is_hidden_until_rateio_is_checked(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog, _ = _dialog(session_factory)

    assert dialog.split_check.isVisibleTo(dialog)
    assert not dialog.split_list.isVisibleTo(dialog)

    dialog.split_check.setChecked(True)

    assert dialog.split_list.isVisibleTo(dialog)


def test_list_has_the_owner_checked_and_the_debtors_unchecked(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog, refs = _dialog(session_factory)

    assert _participants(dialog.split_list) == {
        refs["maychell"]: Qt.CheckState.Checked,
        refs["richard"]: Qt.CheckState.Unchecked,
        refs["sueli"]: Qt.CheckState.Unchecked,
    }


def test_three_people_save_three_equal_expenses(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog, refs = _dialog(session_factory)
    _fill_bill(dialog)
    dialog.split_check.setChecked(True)
    _set_checked(dialog, refs["richard"], True)
    _set_checked(dialog, refs["sueli"], True)

    dialog.on_accept()

    parts = expenses_of(session_factory)
    assert [p.total_amount for p in parts] == [3_000, 3_000, 3_000]
    assert {p.debtor_id for p in parts} == {None, refs["richard"], refs["sueli"]}


def test_unchecking_the_owner_leaves_only_the_debtors(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog, refs = _dialog(session_factory)
    _fill_bill(dialog)
    dialog.split_check.setChecked(True)
    _set_checked(dialog, refs["maychell"], False)
    _set_checked(dialog, refs["richard"], True)
    _set_checked(dialog, refs["sueli"], True)

    dialog.on_accept()

    parts = expenses_of(session_factory)
    assert [p.total_amount for p in parts] == [4_500, 4_500]
    assert {p.debtor_id for p in parts} == {refs["richard"], refs["sueli"]}


def test_preview_lists_each_person_with_the_share(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog, refs = _dialog(session_factory)
    _fill_bill(dialog)
    dialog.split_check.setChecked(True)
    _set_checked(dialog, refs["richard"], True)
    _set_checked(dialog, refs["sueli"], True)

    text = dialog.preview_label.text()

    for name in ("Maychell", "Richard", "Sueli"):
        assert f"{name} R$ 30,00" in text


def test_only_the_owner_checked_shows_the_error_and_saves_nothing(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog, _ = _dialog(session_factory)
    _fill_bill(dialog)
    dialog.split_check.setChecked(True)

    dialog.on_accept()

    assert "devedor" in dialog.error_label.text()
    assert expenses_of(session_factory) == []


def test_a_single_debtor_without_the_owner_shows_the_two_participants_error(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog, refs = _dialog(session_factory)
    _fill_bill(dialog)
    dialog.split_check.setChecked(True)
    _set_checked(dialog, refs["maychell"], False)
    _set_checked(dialog, refs["sueli"], True)

    dialog.on_accept()

    assert "2 participantes" in dialog.error_label.text()
    assert expenses_of(session_factory) == []


def test_recurring_hides_rateio_and_saves_without_splitting(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog, refs = _dialog(session_factory)
    dialog.split_check.setChecked(True)
    _set_checked(dialog, refs["richard"], True)

    _select_by_data(dialog.recurring_combo, True)

    assert not dialog.split_check.isVisibleTo(dialog)
    assert not dialog.split_list.isVisibleTo(dialog)
    assert dialog.split_check.isChecked() is False


def test_edit_mode_hides_rateio(
    qt_app: object, session_factory: SessionFactory
) -> None:
    from tests.ui.rateio_support import installments_of, rateio_draft, save_rateio

    refs = seed_rateio_refs(session_factory)
    save_rateio(session_factory, rateio_draft(refs, debtors=["richard"]))
    installment_id = installments_of(session_factory, expenses_of(session_factory)[0].id)[0].id

    dialog = ExpenseDialog(session_factory=session_factory, installment_id=installment_id)

    assert not dialog.split_check.isVisibleTo(dialog)
    assert not dialog.split_list.isVisibleTo(dialog)
