"""Recurring purchases (N monthly occurrences) and hidden installment fields.

RED phase for the recurrence feature. Each recurring month is an independent
Expense with a single 1/1 installment (no schema change). "N months" includes
the purchase month. Only the first occurrence may be born paid for immediate
methods; later months stay pending.

Contract note: for a Vale the installment fields are now *hidden* (they used to
be only disabled). The locked spin value/maximum/enabled state asserted in
``test_expense_form_voucher.py`` is unchanged, the fields are simply not shown.
"""

from datetime import date

import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PaymentRepository,
)

from tests.ui.card_support import ensure_support_refs, reset_card_tables, seed_card
from tests.ui.person_support import seed_person
from tests.ui.voucher_support import seed_voucher
from ui.dto import CardRef, ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import (
    MAX_RECURRENCE_MONTHS,
    MIN_RECURRENCE_MONTHS,
    ExpenseFormViewModel,
    compute_visibility,
)
from ui.windows.expense_dialog import ExpenseDialog

PURCHASE = date(2026, 11, 10)


# ------------------------------------------------------------ visibility


def test_voucher_hides_installment_fields() -> None:
    visibility = compute_visibility("voucher", False, total_installments=1)

    assert visibility.show_installments is False
    assert visibility.show_current_installment is False
    assert visibility.show_value_type is False
    assert visibility.show_recurrence_months is False


def test_recurring_hides_installment_fields_and_shows_months() -> None:
    visibility = compute_visibility("pix", False, recurring=True)

    assert visibility.show_installments is False
    assert visibility.show_current_installment is False
    assert visibility.show_value_type is False
    assert visibility.show_recurrence_months is True


def test_recurring_voucher_shows_months_and_hides_installments() -> None:
    visibility = compute_visibility("voucher", False, recurring=True)

    assert visibility.show_recurrence_months is True
    assert visibility.show_installments is False


def test_non_recurring_other_methods_keep_installment_fields() -> None:
    visibility = compute_visibility("pix", False, total_installments=3)

    assert visibility.show_installments is True
    assert visibility.show_current_installment is True
    assert visibility.show_value_type is True
    assert visibility.show_recurrence_months is False


# ------------------------------------------------------------ validation


def _draft(**overrides: object) -> ExpenseDraft:
    draft = ExpenseDraft(
        name="Netflix",
        total_amount=5_000,
        ref_month=PURCHASE.month,
        ref_year=PURCHASE.year,
        person_id=1,
        category_id=1,
        payment_method_id=1,
        payment_method_type="pix",
        total_installments=1,
        purchase_date=PURCHASE,
        user_due_date=None,
        modality=None,
        debtor_id=None,
        split=False,
        split_debtor_ids=[],
        card=None,
        recurrence_months=12,
    )
    for key, value in overrides.items():
        setattr(draft, key, value)
    return draft


def test_valid_recurring_draft_has_no_errors() -> None:
    assert ExpenseFormViewModel().validate(_draft()) == []


def test_recurrence_limits_are_two_and_sixty() -> None:
    assert (MIN_RECURRENCE_MONTHS, MAX_RECURRENCE_MONTHS) == (2, 60)


@pytest.mark.parametrize("months", [1, 61, 500, -3])
def test_months_outside_range_name_the_value(months: int) -> None:
    errors = ExpenseFormViewModel().validate(_draft(recurrence_months=months))

    assert len(errors) == 1
    assert str(months) in errors[0] and "2" in errors[0] and "60" in errors[0]


def test_recurrence_with_installments_is_an_error() -> None:
    errors = ExpenseFormViewModel().validate(_draft(total_installments=3))

    assert any("3" in e and "recorr" in e.lower() for e in errors)


def test_recurrence_with_current_installment_is_an_error() -> None:
    errors = ExpenseFormViewModel().validate(_draft(current_installment=2))

    assert any("recorr" in e.lower() for e in errors)


def test_recurrence_with_split_is_valid() -> None:
    """Contract change: a fixed monthly bill can be shared (rateio + recurrence).

    It used to be rejected ("Compra recorrente não aceita divisão"); see
    tests/ui/test_rateio_recurring.py for the persistence rules.
    """
    errors = ExpenseFormViewModel().validate(
        _draft(split=True, split_debtor_ids=[2])
    )

    assert errors == []


def test_non_recurring_draft_ignores_recurrence_rules() -> None:
    assert ExpenseFormViewModel().validate(_draft(recurrence_months=0)) == []


# ------------------------------------------------------------ preview text


def test_recurrence_summary_describes_the_range() -> None:
    summary = ExpenseFormViewModel().build_recurrence_summary(_draft(), None)

    assert summary == "12x mensais de R$ 50,00 — de 10/11/2026 a 10/10/2027"


def test_recurrence_summary_reports_invalid_input() -> None:
    summary = ExpenseFormViewModel().build_recurrence_summary(
        _draft(total_amount=0), None
    )

    assert "0" in summary and "inválido" in summary.lower()


# ------------------------------------------------------------ persistence


@pytest.fixture
def refs(session_factory: sessionmaker[Session]) -> dict[str, int]:
    reset_card_tables(session_factory)
    person_id, category_id = ensure_support_refs(session_factory)
    ids: dict[str, int] = {"person_id": person_id, "category_id": category_id}
    with unit_of_work(session_factory) as session:
        repo = PaymentMethodRepository(session)
        for name, kind in (("Pix", "pix"), ("Dinheiro", "cash"), ("Boleto", "boleto")):
            ids[kind] = repo.add(name=name, type=kind)
    return ids


def _save_draft(
    refs: dict[str, int], method: str, **overrides: object
) -> ExpenseDraft:
    draft = _draft(
        person_id=refs["person_id"],
        category_id=refs["category_id"],
        payment_method_id=refs.get(method, 0),  # card/voucher override the id
        payment_method_type=method,
    )
    for key, value in overrides.items():
        setattr(draft, key, value)
    return draft


def _all_expenses(
    session_factory: sessionmaker[Session], months: list[tuple[int, int]]
) -> list:
    with unit_of_work(session_factory) as session:
        repo = ExpenseRepository(session)
        found = [e for month, year in months for e in repo.list_by_period(year, month)]
    return found


def _first_months(count: int) -> list[tuple[int, int]]:
    return [((10 + k) % 12 + 1, 2026 + (10 + k) // 12) for k in range(count)]


def _installments_of(session_factory: sessionmaker[Session], expense_id: int) -> list:
    with unit_of_work(session_factory) as session:
        return list(InstallmentRepository(session).list_by_expense(expense_id))


def test_twelve_months_create_twelve_independent_expenses(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    result = ExpenseFormViewModel(session_factory).save(_save_draft(refs, "pix"))

    assert result.ok, result.errors
    expenses = _all_expenses(session_factory, _first_months(12))
    assert len(expenses) == 12
    assert {e.total_installments for e in expenses} == {1}
    assert {e.group_id for e in expenses} == {None}
    assert {e.name for e in expenses} == {"Netflix"}
    assert {e.total_amount for e in expenses} == {5_000}


def test_each_occurrence_has_one_installment_one_of_one(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    ExpenseFormViewModel(session_factory).save(_save_draft(refs, "pix"))

    for expense in _all_expenses(session_factory, _first_months(12)):
        installments = _installments_of(session_factory, expense.id)
        assert [(i.number, i.amount) for i in installments] == [(1, 5_000)]


def test_competence_is_consecutive_across_the_year_rollover(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    ExpenseFormViewModel(session_factory).save(_save_draft(refs, "pix"))

    expenses = _all_expenses(session_factory, _first_months(12))
    assert [(e.ref_month, e.ref_year) for e in expenses] == _first_months(12)


def test_returned_expense_id_is_the_first_occurrence(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    result = ExpenseFormViewModel(session_factory).save(_save_draft(refs, "pix"))

    first = _all_expenses(session_factory, _first_months(1))[0]
    assert result.expense_id == first.id


def test_pix_due_dates_advance_month_by_month(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    draft = _save_draft(refs, "pix", recurrence_months=3)
    ExpenseFormViewModel(session_factory).save(draft)

    dues = [
        _installments_of(session_factory, e.id)[0].due_date
        for e in _all_expenses(session_factory, _first_months(3))
    ]
    assert dues == [date(2026, 11, 10), date(2026, 12, 10), date(2027, 1, 10)]


def test_boleto_due_dates_advance_from_the_user_date(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    draft = _save_draft(
        refs,
        "boleto",
        recurrence_months=3,
        purchase_date=None,
        user_due_date=date(2026, 11, 20),
    )
    ExpenseFormViewModel(session_factory).save(draft)

    dues = [
        _installments_of(session_factory, e.id)[0].due_date
        for e in _all_expenses(session_factory, _first_months(3))
    ]
    assert dues == [date(2026, 11, 20), date(2026, 12, 20), date(2027, 1, 20)]


def test_credit_card_follows_the_invoice_each_month(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    card = seed_card(session_factory, "Roxinho", closing_day=3, due_day=10)
    ref = CardRef(
        id=card.id,
        payment_method_id=card.payment_method_id,
        nickname=card.nickname,
        closing_day=card.closing_day,
        due_day=card.due_day,
    )
    draft = _save_draft(
        refs,
        "card",
        recurrence_months=3,
        modality="credit",
        payment_method_id=card.payment_method_id,
        card=ref,
    )

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert result.ok, result.errors
    rows = [
        _installments_of(session_factory, e.id)[0]
        for e in _all_expenses(session_factory, _first_months(3))
    ]
    assert [r.due_date for r in rows] == [
        date(2026, 12, 10),
        date(2027, 1, 10),
        date(2027, 2, 10),
    ]
    assert [(r.reference_month, r.reference_year) for r in rows] == _first_months(3)


def _paid_amounts(session_factory: sessionmaker[Session], months: int) -> list[int]:
    paid: list[int] = []
    with unit_of_work(session_factory) as session:
        payments = PaymentRepository(session)
        for expense in _all_expenses(session_factory, _first_months(months)):
            inst = InstallmentRepository(session).list_by_expense(expense.id)[0]
            paid.append(sum(p.amount for p in payments.list_by_installment(inst.id)))
    return paid


def test_only_the_first_cash_occurrence_is_born_paid(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    draft = _save_draft(refs, "cash", recurrence_months=3)
    ExpenseFormViewModel(session_factory).save(draft)

    assert _paid_amounts(session_factory, 3) == [5_000, 0, 0]


def test_only_the_first_voucher_occurrence_is_born_paid(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    owner = seed_person(session_factory, "Sueli")
    voucher = seed_voucher(session_factory, "Alelo", owner)
    draft = _save_draft(refs, "pix", recurrence_months=3)
    draft.payment_method_id = voucher.payment_method_id
    draft.payment_method_type = "voucher"

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert result.ok, result.errors
    assert _paid_amounts(session_factory, 3) == [5_000, 0, 0]


def test_only_the_first_debit_occurrence_is_born_paid(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    card = seed_card(session_factory, "Debito")
    ref = CardRef(
        id=card.id,
        payment_method_id=card.payment_method_id,
        nickname=card.nickname,
        closing_day=card.closing_day,
        due_day=card.due_day,
    )
    draft = _save_draft(
        refs,
        "card",
        recurrence_months=3,
        modality="debit",
        payment_method_id=card.payment_method_id,
        card=ref,
    )
    ExpenseFormViewModel(session_factory).save(draft)

    assert _paid_amounts(session_factory, 3) == [5_000, 0, 0]


def test_failure_on_the_fifth_occurrence_rolls_everything_back(
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = InstallmentRepository.add
    calls = {"count": 0}

    def failing_add(self: InstallmentRepository, installment: object) -> object:
        calls["count"] += 1
        if calls["count"] == 5:
            raise SQLAlchemyError("boom on 5th occurrence")
        return original(self, installment)  # type: ignore[arg-type]

    monkeypatch.setattr(InstallmentRepository, "add", failing_add)

    result = ExpenseFormViewModel(session_factory).save(_save_draft(refs, "pix"))

    assert result.ok is False and result.errors
    assert _all_expenses(session_factory, _first_months(12)) == []


def test_invalid_recurrence_persists_nothing(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    result = ExpenseFormViewModel(session_factory).save(
        _save_draft(refs, "pix", recurrence_months=1)
    )

    assert result.ok is False
    assert _all_expenses(session_factory, _first_months(12)) == []


# ------------------------------------------------------------------ dialog


@pytest.fixture
def seeded(session_factory: sessionmaker[Session]) -> dict[str, int]:
    reset_card_tables(session_factory)
    owner = seed_person(session_factory, "Sueli")
    voucher = seed_voucher(session_factory, "Alelo", owner)
    ensure_support_refs(session_factory)
    with unit_of_work(session_factory) as session:
        pix_id = PaymentMethodRepository(session).add(name="Pix", type="pix")
    return {"voucher_id": voucher.payment_method_id, "pix_id": pix_id}


def _select(combo: object, value: object) -> None:
    index = combo.findData(value)
    assert index >= 0, f"no combo entry for {value!r}"
    combo.setCurrentIndex(index)


def _installment_widgets(dialog: ExpenseDialog) -> list[object]:
    return [
        dialog.installments_spin,
        dialog.current_installment_spin,
        dialog.value_type_combo,
    ]


def test_dialog_hides_installment_fields_for_a_voucher(
    qt_app: object, session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)

    _select(dialog.payment_method_combo, seeded["voucher_id"])

    for widget in _installment_widgets(dialog):
        assert not widget.isVisibleTo(dialog)


def test_dialog_shows_installment_fields_again_after_leaving_the_voucher(
    qt_app: object, session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)
    _select(dialog.payment_method_combo, seeded["voucher_id"])

    _select(dialog.payment_method_combo, seeded["pix_id"])

    assert dialog.installments_spin.isVisibleTo(dialog)
    assert dialog.current_installment_spin.isVisibleTo(dialog)


def test_dialog_recurring_defaults_to_no_with_months_hidden(
    qt_app: object, session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)

    assert dialog.recurring_combo.currentData() is False
    assert not dialog.recurrence_months_spin.isVisibleTo(dialog)
    assert (dialog.recurrence_months_spin.minimum(), dialog.recurrence_months_spin.maximum()) == (2, 60)
    assert dialog.recurrence_months_spin.value() == 12


def test_dialog_recurring_yes_hides_installments_and_shows_months(
    qt_app: object, session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)
    _select(dialog.payment_method_combo, seeded["pix_id"])

    _select(dialog.recurring_combo, True)

    assert dialog.recurrence_months_spin.isVisibleTo(dialog)
    for widget in _installment_widgets(dialog):
        assert not widget.isVisibleTo(dialog)


def test_dialog_recurring_back_to_no_restores_installments(
    qt_app: object, session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)
    _select(dialog.payment_method_combo, seeded["pix_id"])
    _select(dialog.recurring_combo, True)

    _select(dialog.recurring_combo, False)

    assert dialog.installments_spin.isVisibleTo(dialog)
    assert not dialog.recurrence_months_spin.isVisibleTo(dialog)


def test_dialog_draft_carries_months_and_single_installment(
    qt_app: object, session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)
    dialog.name_edit.setText("Netflix")
    dialog.amount_edit.setText("50,00")
    dialog.purchase_date_edit.setText("10/11/2026")
    _select(dialog.payment_method_combo, seeded["pix_id"])
    dialog.installments_spin.setValue(5)
    _select(dialog.recurring_combo, True)
    dialog.recurrence_months_spin.setValue(6)

    draft = dialog._build_draft()

    assert draft.recurrence_months == 6
    assert (draft.total_installments, draft.current_installment) == (1, 1)
    assert draft.value_type == "total"


def test_dialog_draft_is_not_recurring_by_default(
    qt_app: object, session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)
    dialog.name_edit.setText("Compra")
    dialog.amount_edit.setText("50,00")
    dialog.purchase_date_edit.setText("10/11/2026")
    _select(dialog.payment_method_combo, seeded["pix_id"])

    assert dialog._build_draft().recurrence_months == 0


def test_dialog_preview_shows_the_recurrence_summary(
    qt_app: object, session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)
    dialog.amount_edit.setText("50,00")
    dialog.purchase_date_edit.setText("10/11/2026")
    _select(dialog.payment_method_combo, seeded["pix_id"])
    _select(dialog.recurring_combo, True)

    assert dialog.preview_label.text() == (
        "12x mensais de R$ 50,00 — de 10/11/2026 a 10/10/2027"
    )


def test_dialog_saves_a_recurring_expense_for_every_month(
    qt_app: object, session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)
    dialog.name_edit.setText("Netflix")
    dialog.amount_edit.setText("50,00")
    dialog.purchase_date_edit.setText("10/11/2026")
    _select(dialog.payment_method_combo, seeded["pix_id"])
    _select(dialog.recurring_combo, True)
    dialog.recurrence_months_spin.setValue(4)

    dialog.on_accept()

    assert len(_all_expenses(session_factory, _first_months(4))) == 4
