"""Session memory of the expense form: the next dialog opens prefilled.

The memory holds every field of the last saved expense except name and amount,
so a user entering many expenses on the same card changes fewer fields.
"""

from dataclasses import replace

from PySide6.QtCore import Qt
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Card

from db.repositories import CardRepository, PaymentMethodRepository

from tests.ui.edit_support import installment_ids
from tests.ui.rateio_support import rateio_draft, save_rateio, seed_rateio_refs
from ui.unit_of_work import unit_of_work
from ui.windows._expense_form_memory import (
    ExpenseFormMemory,
    apply_form,
    capture_form,
)
from ui.windows.expense_dialog import ExpenseDialog
from ui.windows.main_window import MainWindow

SessionFactory = sessionmaker[Session]
_ID_ROLE = Qt.ItemDataRole.UserRole


def _seed(session_factory: SessionFactory) -> dict[str, int]:
    """Rateio refs plus a card method (Nubank) and a Vale method (Alelo)."""
    refs = seed_rateio_refs(session_factory)
    with unit_of_work(session_factory) as session:
        methods = PaymentMethodRepository(session)
        refs["card"] = methods.add(name="Nubank", type="card")
        refs["vale"] = methods.add(name="Alelo", type="voucher")
        CardRepository(session).add(
            Card(
                payment_method_id=refs["card"],
                nickname="Roxinho",
                bank="Nubank",
                closing_day=3,
                due_day=11,
            )
        )
    return refs


def _select(combo: object, value: object) -> None:
    index = combo.findData(value)
    assert index >= 0, f"no combo entry for {value}"
    combo.setCurrentIndex(index)


def _checked_ids(dialog: ExpenseDialog) -> set[int]:
    items = [dialog.split_list.item(row) for row in range(dialog.split_list.count())]
    return {
        item.data(_ID_ROLE)
        for item in items
        if item.checkState() == Qt.CheckState.Checked
    }


def _fill_card_form(dialog: ExpenseDialog, refs: dict[str, int]) -> None:
    """A distinctive card/credit plan so every remembered field differs from default."""
    _select(dialog.category_combo, refs["category2"])
    _select(dialog.payment_method_combo, refs["card"])
    _select(dialog.modality_combo, "debit")
    dialog.installments_spin.setValue(3)
    dialog.current_installment_spin.setValue(2)
    _select(dialog.value_type_combo, "total")
    dialog.purchase_date_edit.setText("10/12/2026")
    dialog.due_date_edit.setText("20/12/2026")
    dialog.name_edit.setText("Mercado")
    dialog.amount_edit.setText("90,00")


def _save_pix(dialog: ExpenseDialog, refs: dict[str, int]) -> None:
    _select(dialog.category_combo, refs["category2"])
    _select(dialog.payment_method_combo, refs["pix"])
    dialog.name_edit.setText("Conta")
    dialog.amount_edit.setText("50,00")
    dialog.purchase_date_edit.setText("10/12/2026")
    dialog.on_accept()


def test_recall_is_none_before_any_save() -> None:
    assert ExpenseFormMemory().recall() is None


def test_remember_then_recall_returns_the_same_form(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)
    form = capture_form(dialog)
    memory = ExpenseFormMemory()

    memory.remember(form)

    assert memory.recall() == form


def test_round_trip_restores_every_field_except_name_and_amount(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = _seed(session_factory)
    source = ExpenseDialog(session_factory=session_factory)
    _fill_card_form(source, refs)
    target = ExpenseDialog(session_factory=session_factory)

    apply_form(target, capture_form(source))

    assert target.category_combo.currentData() == refs["category2"]
    assert target.payment_method_combo.currentData() == refs["card"]
    assert target.modality_combo.currentData() == "debit"
    assert target.installments_spin.value() == 3
    assert target.current_installment_spin.value() == 2
    assert target.value_type_combo.currentData() == "total"
    assert target.purchase_date_edit.text() == "10/12/2026"
    assert target.due_date_edit.text() == "20/12/2026"
    assert target.name_edit.text() == ""
    assert target.amount_edit.text() == ""


def test_round_trip_restores_person_debtor_and_recurrence(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = _seed(session_factory)
    source = ExpenseDialog(session_factory=session_factory)
    _select(source.person_combo, refs["maychell"])
    _select(source.debtor_combo, refs["sueli"])
    _select(source.recurring_combo, True)
    source.recurrence_months_spin.setValue(6)
    target = ExpenseDialog(session_factory=session_factory)

    apply_form(target, capture_form(source))

    assert target.person_combo.currentData() == refs["maychell"]
    assert target.debtor_combo.currentData() == refs["sueli"]
    assert target.recurring_combo.currentData() is True
    assert target.recurrence_months_spin.value() == 6


def test_ids_missing_from_the_combos_are_skipped_without_new_entries(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _seed(session_factory)
    target = ExpenseDialog(session_factory=session_factory)
    before = {
        "category": (target.category_combo.currentData(), target.category_combo.count()),
        "method": (
            target.payment_method_combo.currentData(),
            target.payment_method_combo.count(),
        ),
        "person": (target.person_combo.currentData(), target.person_combo.count()),
    }
    stale = replace(
        capture_form(target),
        category_id=987_654,
        payment_method_id=987_654,
        person_id=987_654,
    )

    apply_form(target, stale)

    assert before["category"] == (
        target.category_combo.currentData(), target.category_combo.count()
    )
    assert before["method"] == (
        target.payment_method_combo.currentData(),
        target.payment_method_combo.count(),
    )
    assert before["person"] == (
        target.person_combo.currentData(), target.person_combo.count()
    )


def test_restored_card_shows_the_modality_row(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = _seed(session_factory)
    source = ExpenseDialog(session_factory=session_factory)
    _select(source.payment_method_combo, refs["card"])
    memory = ExpenseFormMemory()
    memory.remember(capture_form(source))

    target = ExpenseDialog(session_factory=session_factory, memory=memory)

    assert target.modality_combo.isVisibleTo(target)


def test_restored_vale_keeps_the_installments_locked(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = _seed(session_factory)
    source = ExpenseDialog(session_factory=session_factory)
    _select(source.payment_method_combo, refs["vale"])
    memory = ExpenseFormMemory()
    memory.remember(capture_form(source))

    target = ExpenseDialog(session_factory=session_factory, memory=memory)

    assert target.installments_spin.maximum() == 1
    assert not target.installments_spin.isEnabled()


def test_round_trip_restores_the_rateio_participants(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = _seed(session_factory)
    source = ExpenseDialog(session_factory=session_factory)
    _select(source.person_combo, refs["maychell"])
    source.split_check.setChecked(True)
    for row in range(source.split_list.count()):
        item = source.split_list.item(row)
        wanted = item.data(_ID_ROLE) == refs["richard"]
        item.setCheckState(
            Qt.CheckState.Checked if wanted else Qt.CheckState.Unchecked
        )
    target = ExpenseDialog(session_factory=session_factory)

    apply_form(target, capture_form(source))

    assert target.split_check.isChecked()
    assert _checked_ids(target) == {refs["richard"]}


def test_next_dialog_is_prefilled_after_a_successful_save(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = _seed(session_factory)
    memory = ExpenseFormMemory()
    first = ExpenseDialog(session_factory=session_factory, memory=memory)
    _save_pix(first, refs)
    assert first.result() == ExpenseDialog.DialogCode.Accepted

    second = ExpenseDialog(session_factory=session_factory, memory=memory)

    assert second.category_combo.currentData() == refs["category2"]
    assert second.payment_method_combo.currentData() == refs["pix"]
    assert second.name_edit.text() == ""
    assert second.amount_edit.text() == ""


def test_failed_save_leaves_the_memory_unchanged(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = _seed(session_factory)
    memory = ExpenseFormMemory()
    dialog = ExpenseDialog(session_factory=session_factory, memory=memory)
    _select(dialog.category_combo, refs["category2"])
    dialog.amount_edit.setText("não é dinheiro")

    dialog.on_accept()

    assert memory.recall() is None


def test_cancel_leaves_the_memory_unchanged(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = _seed(session_factory)
    memory = ExpenseFormMemory()
    dialog = ExpenseDialog(session_factory=session_factory, memory=memory)
    _select(dialog.category_combo, refs["category2"])

    dialog.reject()

    assert memory.recall() is None


def _unique_pix_installment(
    session_factory: SessionFactory, refs: dict[str, int]
) -> int:
    draft = replace(
        rateio_draft(refs, debtors=[]), split=False, split_debtor_ids=[]
    )
    return installment_ids(session_factory, save_rateio(session_factory, draft))[0]


def test_edit_mode_ignores_and_never_overwrites_the_memory(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = _seed(session_factory)
    installment_id = _unique_pix_installment(session_factory, refs)
    other = ExpenseDialog(session_factory=session_factory)
    _select(other.category_combo, refs["category2"])
    memory = ExpenseFormMemory()
    memory.remember(capture_form(other))
    remembered = memory.recall()

    dialog = ExpenseDialog(
        session_factory=session_factory, memory=memory, installment_id=installment_id
    )
    assert dialog.category_combo.currentData() == refs["category"]
    dialog.name_edit.setText("Renomeado")
    dialog.on_accept()

    assert memory.recall() is remembered


def test_main_window_dialogs_share_one_memory(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = _seed(session_factory)
    window = MainWindow(session_factory=session_factory)
    first = window._default_dialog_factory()
    _save_pix(first, refs)

    second = window._default_dialog_factory()

    assert second.category_combo.currentData() == refs["category2"]
    assert second.payment_method_combo.currentData() == refs["pix"]
