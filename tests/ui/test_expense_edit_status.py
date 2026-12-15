"""Editing an installment's status (Pago / Pendente) from the edit dialog.

The status only touches the clicked installment, whatever the scope, and is
applied after the automatic payments are re-registered so they cannot undo it.
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Payment
from db.repositories import PaymentRepository
from tests.ui.edit_support import (  # noqa: F401  (refs is a fixture)
    create_expense,
    edit_draft,
    installment_ids,
    paid_by_number,
    refs,
)
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_edit import ExpenseEditViewModel
from ui.windows.expense_dialog import ExpenseDialog

SessionFactory = sessionmaker[Session]
TODAY = date(2026, 12, 15)


def _vm(session_factory: SessionFactory) -> ExpenseEditViewModel:
    return ExpenseEditViewModel(session_factory, today=lambda: TODAY)


def _plan(session_factory: SessionFactory, refs: dict[str, int]) -> tuple[int, list[int]]:
    expense_id = create_expense(session_factory, refs, "boleto", installments=3)
    return expense_id, installment_ids(session_factory, expense_id)


def _pay_by_hand(session_factory: SessionFactory, installment_id: int) -> None:
    with unit_of_work(session_factory) as session:
        PaymentRepository(session).add(
            Payment(installment_id=installment_id, date=date(2026, 12, 1), amount=3_000)
        )


def _same_draft(refs: dict[str, int], **overrides: object):
    return edit_draft(refs, "boleto", amount=3_000, installments=3, **overrides)


def test_save_with_paid_true_pays_only_the_clicked_installment(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id, ids = _plan(session_factory, refs)

    result = _vm(session_factory).save(ids[1], _same_draft(refs), paid=True)

    assert result.ok
    assert paid_by_number(session_factory, expense_id) == [0, 3_000, 0]
    with unit_of_work(session_factory) as session:
        [payment] = PaymentRepository(session).list_by_installment(ids[1])
    assert payment.date == TODAY


def test_save_with_paid_false_reopens_the_clicked_installment(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id, ids = _plan(session_factory, refs)
    _pay_by_hand(session_factory, ids[1])

    _vm(session_factory).save(ids[1], _same_draft(refs), paid=False)

    assert paid_by_number(session_factory, expense_id) == [0, 0, 0]


def test_save_without_a_status_keeps_the_payments(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id, ids = _plan(session_factory, refs)
    _pay_by_hand(session_factory, ids[1])

    _vm(session_factory).save(ids[1], _same_draft(refs, name="Outro nome"))

    assert paid_by_number(session_factory, expense_id) == [0, 3_000, 0]


def test_this_and_following_scope_does_not_spread_the_status(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id, ids = _plan(session_factory, refs)
    draft = edit_draft(refs, "boleto", amount=4_000, installments=3)

    _vm(session_factory).save(ids[1], draft, "this_and_following", paid=True)

    assert paid_by_number(session_factory, expense_id) == [0, 4_000, 0]


def test_status_survives_a_payment_method_change(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "pix")  # auto-paid
    [installment_id] = installment_ids(session_factory, expense_id)
    draft = edit_draft(refs, "cash")  # cash is auto-paid too

    _vm(session_factory).save(installment_id, draft, paid=False)

    assert paid_by_number(session_factory, expense_id) == [0]


def test_target_tells_whether_the_installment_is_paid(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    _, ids = _plan(session_factory, refs)
    _pay_by_hand(session_factory, ids[1])

    vm = _vm(session_factory)

    assert vm.load(ids[1]).paid is True
    assert vm.load(ids[0]).paid is False


def test_new_expense_dialog_hides_the_status_field(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory)

    assert not dialog.form_layout.isRowVisible(dialog.status_combo)


def test_edit_dialog_shows_the_current_status(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    _, ids = _plan(session_factory, refs)
    _pay_by_hand(session_factory, ids[1])

    paid_dialog = ExpenseDialog(session_factory, installment_id=ids[1])
    open_dialog = ExpenseDialog(session_factory, installment_id=ids[0])

    assert paid_dialog.form_layout.isRowVisible(paid_dialog.status_combo)
    assert (paid_dialog.status_combo.currentText(), paid_dialog.status_combo.currentData()) == ("Pago", True)
    assert (open_dialog.status_combo.currentText(), open_dialog.status_combo.currentData()) == ("Pendente", False)


def test_choosing_pago_in_the_dialog_pays_the_installment(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id, ids = _plan(session_factory, refs)
    dialog = ExpenseDialog(session_factory, installment_id=ids[1])

    dialog.status_combo.setCurrentIndex(dialog.status_combo.findData(True))
    dialog.on_accept()

    assert paid_by_number(session_factory, expense_id) == [0, 3_000, 0]


def test_choosing_pendente_in_the_dialog_reopens_the_installment(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id, ids = _plan(session_factory, refs)
    _pay_by_hand(session_factory, ids[1])
    dialog = ExpenseDialog(session_factory, installment_id=ids[1])

    dialog.status_combo.setCurrentIndex(dialog.status_combo.findData(False))
    dialog.on_accept()

    assert paid_by_number(session_factory, expense_id) == [0, 0, 0]
