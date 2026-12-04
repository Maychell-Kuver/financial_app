"""ExpenseEditViewModel: load, classify and save the edit of one installment."""

from dataclasses import replace
from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Payment
from db.repositories import InstallmentRepository, PaymentRepository
from db.repositories.errors import RecordNotFoundError

from tests.ui.edit_support import (  # noqa: F401  (refs is a fixture)
    PURCHASE,
    create_expense,
    edit_draft,
    installment_amounts,
    installment_ids,
    paid_by_number,
    refs,
    stored_expense,
)
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_edit import EditChanges, ExpenseEditViewModel

SessionFactory = sessionmaker[Session]


def _vm(session_factory: SessionFactory) -> ExpenseEditViewModel:
    return ExpenseEditViewModel(session_factory)


def test_load_returns_the_expense_and_the_clicked_installment(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto", installments=3)
    second = installment_ids(session_factory, expense_id)[1]

    target = _vm(session_factory).load(second)

    assert target.expense.id == expense_id
    assert target.installment.number == 2
    assert target.is_plan is True


def test_load_of_a_unique_payment_is_not_a_plan(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")

    target = _vm(session_factory).load(installment_ids(session_factory, expense_id)[0])

    assert target.is_plan is False


def test_load_of_an_unknown_installment_raises(session_factory: SessionFactory) -> None:
    with pytest.raises(RecordNotFoundError):
        _vm(session_factory).load(987_654)


def test_classify_reports_no_change_for_an_identical_draft(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto", installments=3)
    vm = _vm(session_factory)
    target = vm.load(installment_ids(session_factory, expense_id)[1])
    draft = edit_draft(refs, "boleto", amount=3_000, installments=3,
                       due=target.installment.due_date)

    assert vm.classify(target, draft) == EditChanges(False, False)


@pytest.mark.parametrize(
    ("override", "expected"),
    [
        ({"name": "Outro nome"}, EditChanges(True, False)),
        ({"amount": 4_000}, EditChanges(False, True)),
        ({"due": date(2027, 5, 5)}, EditChanges(False, True)),
        ({"name": "Outro", "amount": 4_000}, EditChanges(True, True)),
    ],
)
def test_classify_separates_expense_fields_from_installment_fields(
    session_factory: SessionFactory,
    refs: dict[str, int],
    override: dict,
    expected: EditChanges,
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto", installments=3)
    vm = _vm(session_factory)
    target = vm.load(installment_ids(session_factory, expense_id)[1])
    values = {"amount": 3_000, "due": target.installment.due_date, **override}
    draft = edit_draft(refs, "boleto", installments=3, **values)

    assert vm.classify(target, draft) == expected


def test_classify_sees_a_payment_method_change_as_an_expense_field(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")
    vm = _vm(session_factory)
    target = vm.load(installment_ids(session_factory, expense_id)[0])
    draft = edit_draft(refs, "pix", due=target.installment.due_date)

    assert vm.classify(target, draft).expense_fields is True


def test_saving_a_single_expense_updates_amount_and_total(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")
    installment_id = installment_ids(session_factory, expense_id)[0]

    result = _vm(session_factory).save(
        installment_id, edit_draft(refs, "boleto", amount=12_000, name="Novo nome")
    )

    assert result.ok, result.errors
    assert installment_amounts(session_factory, expense_id) == [12_000]
    saved = stored_expense(session_factory, expense_id)
    assert (saved.name, saved.total_amount) == ("Novo nome", 12_000)


def test_single_expense_due_date_in_another_month_moves_its_competence(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")
    installment_id = installment_ids(session_factory, expense_id)[0]

    result = _vm(session_factory).save(
        installment_id, edit_draft(refs, "boleto", due=date(2027, 2, 5))
    )

    assert result.ok, result.errors
    with unit_of_work(session_factory) as session:
        moved = InstallmentRepository(session).get(installment_id)
    assert (moved.due_date, moved.reference_month, moved.reference_year) == (
        date(2027, 2, 5), 2, 2027
    )
    saved = stored_expense(session_factory, expense_id)
    assert (saved.ref_month, saved.ref_year) == (2, 2027)


def test_auto_paid_expense_keeps_its_payment_in_step_with_the_amount(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(
        session_factory, refs, "cash", purchase_date=PURCHASE
    )
    installment_id = installment_ids(session_factory, expense_id)[0]
    assert paid_by_number(session_factory, expense_id) == [9_000]

    result = _vm(session_factory).save(
        installment_id,
        edit_draft(refs, "cash", amount=12_000, purchase_date=PURCHASE, due=PURCHASE),
    )

    assert result.ok, result.errors
    assert paid_by_number(session_factory, expense_id) == [12_000]


def test_switching_from_cash_to_boleto_removes_the_automatic_payment(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(
        session_factory, refs, "cash", purchase_date=PURCHASE
    )
    installment_id = installment_ids(session_factory, expense_id)[0]

    result = _vm(session_factory).save(
        installment_id, edit_draft(refs, "boleto", purchase_date=PURCHASE, due=PURCHASE)
    )

    assert result.ok, result.errors
    assert paid_by_number(session_factory, expense_id) == [0]


def test_switching_from_boleto_to_cash_registers_the_automatic_payment(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")
    installment_id = installment_ids(session_factory, expense_id)[0]

    result = _vm(session_factory).save(
        installment_id, edit_draft(refs, "cash", purchase_date=PURCHASE, due=PURCHASE)
    )

    assert result.ok, result.errors
    assert paid_by_number(session_factory, expense_id) == [9_000]


def test_only_this_changes_a_single_installment(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto", installments=3)
    second = installment_ids(session_factory, expense_id)[1]
    vm = _vm(session_factory)
    due = vm.load(second).installment.due_date

    result = vm.save(
        second, edit_draft(refs, "boleto", amount=4_000, installments=3, due=due),
        "only_this",
    )

    assert result.ok, result.errors
    assert installment_amounts(session_factory, expense_id) == [3_000, 4_000, 3_000]
    assert stored_expense(session_factory, expense_id).total_amount == 10_000


def test_this_and_following_changes_the_clicked_and_later_installments(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto", installments=3)
    second = installment_ids(session_factory, expense_id)[1]
    vm = _vm(session_factory)
    due = vm.load(second).installment.due_date

    result = vm.save(
        second, edit_draft(refs, "boleto", amount=4_000, installments=3, due=due),
        "this_and_following",
    )

    assert result.ok, result.errors
    assert installment_amounts(session_factory, expense_id) == [3_000, 4_000, 4_000]
    assert stored_expense(session_factory, expense_id).total_amount == 11_000


def test_expense_fields_apply_to_the_whole_plan(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto", installments=3)
    second = installment_ids(session_factory, expense_id)[1]
    vm = _vm(session_factory)
    due = vm.load(second).installment.due_date

    result = vm.save(
        second,
        edit_draft(refs, "boleto", amount=3_000, installments=3, due=due, name="Geladeira"),
        "only_this",
    )

    assert result.ok, result.errors
    assert stored_expense(session_factory, expense_id).name == "Geladeira"
    assert installment_amounts(session_factory, expense_id) == [3_000, 3_000, 3_000]


def test_manually_paid_installments_are_protected_and_reported(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto", installments=3)
    ids = installment_ids(session_factory, expense_id)
    with unit_of_work(session_factory) as session:
        PaymentRepository(session).add(
            Payment(installment_id=ids[2], date=date(2027, 1, 20), amount=3_000)
        )
    vm = _vm(session_factory)
    due = vm.load(ids[1]).installment.due_date

    result = vm.save(
        ids[1], edit_draft(refs, "boleto", amount=4_000, installments=3, due=due),
        "this_and_following",
    )

    assert result.ok, result.errors
    assert result.skipped_numbers == [3]
    assert installment_amounts(session_factory, expense_id) == [3_000, 4_000, 3_000]
    assert paid_by_number(session_factory, expense_id) == [0, 0, 3_000]


def test_invalid_draft_is_rejected_and_nothing_is_written(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")
    installment_id = installment_ids(session_factory, expense_id)[0]

    result = _vm(session_factory).save(
        installment_id, edit_draft(refs, "boleto", name="   ")
    )

    assert result.ok is False
    assert any("Nome" in message for message in result.errors)
    assert stored_expense(session_factory, expense_id).name == "Compra"


def test_missing_due_date_is_rejected(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")
    installment_id = installment_ids(session_factory, expense_id)[0]
    draft = replace(edit_draft(refs, "boleto"), user_due_date=None, purchase_date=PURCHASE)

    result = _vm(session_factory).save(installment_id, draft)

    assert result.ok is False
    assert any("vencimento" in message for message in result.errors)
