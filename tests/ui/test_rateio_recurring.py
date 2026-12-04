"""Rateio combined with a recurring bill (e.g. the internet shared with a brother).

Each month is its own 1/1 bill split among the same people, with its own
``group_id``. Only the first month may be born paid (immediate methods).
"""

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import PaymentRepository

from tests.ui.rateio_support import (
    expenses_of,
    installments_of,
    rateio_draft,
    save_rateio,
    seed_rateio_refs,
)
from tests.ui.test_rateio_dialog import (
    _fill_bill,
    _select_by_data,
    _set_checked,
)
from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel
from ui.windows.expense_dialog import ExpenseDialog

SessionFactory = sessionmaker[Session]
MONTHS = [(2026, 12)] + [(2027, month) for month in range(1, 12)]


def _internet(refs: dict[str, int], **overrides: object) -> ExpenseDraft:
    """R$ 100,00 every month for 12 months, shared with the brother (Richard)."""
    draft = rateio_draft(refs, debtors=["richard"], name="Internet", total=10_000)
    draft.recurrence_months = 12
    for key, value in overrides.items():
        setattr(draft, key, value)
    return draft


def _paid(session_factory: SessionFactory, expense_id: int) -> int:
    installment = installments_of(session_factory, expense_id)[0]
    with unit_of_work(session_factory) as session:
        return PaymentRepository(session).total_paid_for_installment(installment.id)


def test_every_month_has_one_expense_per_person(session_factory: SessionFactory) -> None:
    refs = seed_rateio_refs(session_factory)

    save_rateio(session_factory, _internet(refs))

    for year, month in MONTHS:
        parts = expenses_of(session_factory, year, month)
        assert [p.total_amount for p in parts] == [5_000, 5_000]
        assert {p.debtor_id for p in parts} == {None, refs["richard"]}
        assert {p.name for p in parts} == {"Internet"}
        assert {p.total_installments for p in parts} == {1}


def test_each_month_is_its_own_group(session_factory: SessionFactory) -> None:
    refs = seed_rateio_refs(session_factory)

    save_rateio(session_factory, _internet(refs))

    groups = []
    for year, month in MONTHS:
        month_groups = {p.group_id for p in expenses_of(session_factory, year, month)}
        assert len(month_groups) == 1 and None not in month_groups
        groups.append(month_groups.pop())
    assert len(set(groups)) == 12


def test_only_the_first_month_is_born_paid(session_factory: SessionFactory) -> None:
    refs = seed_rateio_refs(session_factory)

    save_rateio(session_factory, _internet(refs))

    first = expenses_of(session_factory, *MONTHS[0])
    later = expenses_of(session_factory, *MONTHS[1])
    assert [_paid(session_factory, p.id) for p in first] == [5_000, 5_000]
    assert [_paid(session_factory, p.id) for p in later] == [0, 0]


def test_recurring_rateio_without_the_owner(session_factory: SessionFactory) -> None:
    refs = seed_rateio_refs(session_factory)
    draft = _internet(refs, split_include_owner=False)
    draft.split_debtor_ids = [refs["richard"], refs["sueli"]]

    save_rateio(session_factory, draft)

    parts = expenses_of(session_factory, *MONTHS[3])
    assert [p.total_amount for p in parts] == [5_000, 5_000]
    assert None not in {p.debtor_id for p in parts}


def test_recurring_rateio_still_needs_two_participants(
    session_factory: SessionFactory,
) -> None:
    refs = seed_rateio_refs(session_factory)
    draft = _internet(refs, split_include_owner=False)

    errors = ExpenseFormViewModel().validate(draft)

    assert any("2 participantes" in error for error in errors)


def test_dialog_saves_a_recurring_rateio(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = seed_rateio_refs(session_factory)
    dialog = ExpenseDialog(session_factory=session_factory)
    _select_by_data(dialog.payment_method_combo, refs["pix"])
    _fill_bill(dialog, "100,00")
    dialog.name_edit.setText("Internet")
    _select_by_data(dialog.recurring_combo, True)
    dialog.split_check.setChecked(True)
    _set_checked(dialog, refs["richard"], True)

    dialog.on_accept()

    for year, month in MONTHS:
        parts = expenses_of(session_factory, year, month)
        assert [p.total_amount for p in parts] == [5_000, 5_000]


def test_dialog_preview_shows_the_shares_and_the_recurrence(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = seed_rateio_refs(session_factory)
    dialog = ExpenseDialog(session_factory=session_factory)
    _select_by_data(dialog.payment_method_combo, refs["pix"])
    _fill_bill(dialog, "100,00")
    _select_by_data(dialog.recurring_combo, True)
    dialog.split_check.setChecked(True)
    _set_checked(dialog, refs["richard"], True)

    text = dialog.preview_label.text()

    assert "Maychell R$ 50,00" in text and "Richard R$ 50,00" in text
    assert "mensais" in text
