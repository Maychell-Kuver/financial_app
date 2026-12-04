"""Editing one part of a rateio propagates the shared fields to the whole group.

Shared: name, category, payment method, modality, purchase date, owner and the
installment due dates (by number). Individual: debtor, amount and total.
"""

from dataclasses import replace
from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Expense, Installment

from tests.ui.person_support import seed_person
from tests.ui.rateio_support import (
    expenses_of,
    installments_of,
    rateio_draft,
    save_rateio,
    seed_rateio_refs,
)
from ui.dto import ExpenseDraft
from ui.viewmodels.expense_edit import ExpenseEditViewModel
from ui.windows.expense_dialog import ExpenseDialog

SessionFactory = sessionmaker[Session]


class GroupPromptRecorder:
    """Named fake for every dialog prompt; records which ones were asked."""

    def __init__(self, *, group_answer: bool = True) -> None:
        self._group_answer = group_answer
        self.calls: list[str] = []
        self.group_sizes: list[int] = []

    def confirm_all(self, total_installments: int) -> bool:
        self.calls.append("confirm_all")
        return True

    def confirm_group(self, parts: int) -> bool:
        self.calls.append("confirm_group")
        self.group_sizes.append(parts)
        return self._group_answer

    def ask_scope(self) -> str:
        self.calls.append("ask_scope")
        return "only_this"

    def notify_skipped(self, numbers: list[int]) -> None:
        self.calls.append("notify_skipped")


def _create_rateio(
    session_factory: SessionFactory, installments: int = 3
) -> tuple[dict[str, int], list[Expense]]:
    """Boleto of 900,00 in 3 installments split among 3 people (100,00 each)."""
    refs = seed_rateio_refs(session_factory)
    draft = rateio_draft(
        refs,
        debtors=["richard", "sueli"],
        name="Geladeira",
        total=90_000,
        installments=installments,
        method="boleto",
    )
    save_rateio(session_factory, draft)
    return refs, expenses_of(session_factory)


def _draft_for(
    refs: dict[str, int], expense: Expense, installment: Installment, **changes: object
) -> ExpenseDraft:
    """Edit-dialog draft of one part; ``amount`` is per installment."""
    draft = rateio_draft(refs, debtors=[], method="boleto")
    draft = replace(
        draft,
        name=expense.name,
        total_amount=installment.amount * expense.total_installments,
        total_installments=expense.total_installments,
        debtor_id=expense.debtor_id,
        split=False,
        split_debtor_ids=[],
        purchase_date=expense.purchase_date,
        user_due_date=installment.due_date,
        value_type="installment" if expense.total_installments > 1 else "total",
    )
    return replace(draft, **changes)


def _edit(
    session_factory: SessionFactory,
    refs: dict[str, int],
    part_index: int,
    number: int = 1,
    scope: str = "only_this",
    **changes: object,
) -> None:
    expense = expenses_of(session_factory)[part_index]
    installment = installments_of(session_factory, expense.id)[number - 1]
    draft = _draft_for(refs, expense, installment, **changes)
    result = ExpenseEditViewModel(session_factory).save(installment.id, draft, scope)
    assert result.ok, result.errors


def test_load_reports_how_many_parts_the_group_has(
    session_factory: SessionFactory,
) -> None:
    _, parts = _create_rateio(session_factory)
    first = installments_of(session_factory, parts[0].id)[0]

    target = ExpenseEditViewModel(session_factory).load(first.id)

    assert target.group_size == 3


def test_renaming_one_part_renames_the_whole_group(
    session_factory: SessionFactory,
) -> None:
    refs, _ = _create_rateio(session_factory)

    _edit(session_factory, refs, 1, name="Geladeira nova")

    parts = expenses_of(session_factory)
    assert {p.name for p in parts} == {"Geladeira nova"}


def test_category_and_payment_method_propagate(session_factory: SessionFactory) -> None:
    refs, _ = _create_rateio(session_factory)

    _edit(
        session_factory,
        refs,
        2,
        category_id=refs["category2"],
        payment_method_id=refs["boleto2"],
    )

    parts = expenses_of(session_factory)
    assert {p.category_id for p in parts} == {refs["category2"]}
    assert {p.payment_method_id for p in parts} == {refs["boleto2"]}


def test_debtors_and_amounts_stay_individual(session_factory: SessionFactory) -> None:
    refs, before = _create_rateio(session_factory)

    _edit(session_factory, refs, 0, name="Outro nome")

    after = expenses_of(session_factory)
    assert [p.debtor_id for p in after] == [p.debtor_id for p in before]
    assert [p.total_amount for p in after] == [p.total_amount for p in before]


def test_changing_one_installment_amount_does_not_touch_the_other_parts(
    session_factory: SessionFactory,
) -> None:
    refs, parts = _create_rateio(session_factory)
    before = [[i.amount for i in installments_of(session_factory, p.id)] for p in parts]

    # amount is per installment: 150,00 on installment 2 of the second part only
    _edit(session_factory, refs, 1, number=2, total_amount=15_000 * 3)

    after = [[i.amount for i in installments_of(session_factory, p.id)] for p in parts]
    assert after[0] == before[0]
    assert after[2] == before[2]
    assert after[1][1] == 15_000


def test_due_date_change_moves_the_same_installments_of_every_part(
    session_factory: SessionFactory,
) -> None:
    refs, parts = _create_rateio(session_factory)
    new_due = date(2027, 3, 5)

    _edit(
        session_factory,
        refs,
        0,
        number=2,
        scope="this_and_following",
        user_due_date=new_due,
    )

    dues = [
        [i.due_date for i in installments_of(session_factory, p.id)] for p in parts
    ]
    assert dues[0] == dues[1] == dues[2]
    assert dues[0][1] == new_due


def test_new_owner_who_is_a_debtor_of_another_part_is_rejected(
    session_factory: SessionFactory,
) -> None:
    refs = seed_rateio_refs(session_factory)
    refs["ana"] = seed_person(session_factory, "Ana", type="both")
    save_rateio(
        session_factory,
        rateio_draft(refs, debtors=["ana", "sueli"], name="Geladeira", method="boleto"),
    )
    expense = expenses_of(session_factory)[0]
    installment = installments_of(session_factory, expense.id)[0]
    draft = _draft_for(refs, expense, installment, person_id=refs["ana"])

    result = ExpenseEditViewModel(session_factory).save(installment.id, draft)

    assert result.ok is False
    assert any(str(refs["ana"]) in error for error in result.errors)
    assert {p.person_id for p in expenses_of(session_factory)} == {refs["maychell"]}


def test_expenses_outside_the_group_are_not_touched(
    session_factory: SessionFactory,
) -> None:
    refs, _ = _create_rateio(session_factory)
    other = save_rateio_single(session_factory, refs)

    _edit(session_factory, refs, 0, name="Renomeada")

    parts = {p.id: p for p in expenses_of(session_factory)}
    assert parts[other].name == "Avulsa"


def save_rateio_single(session_factory: SessionFactory, refs: dict[str, int]) -> int:
    """A plain expense (no group) in the same month."""
    draft = replace(
        rateio_draft(refs, debtors=[], name="Avulsa", method="boleto"),
        split=False,
        total_amount=5_000,
    )
    return save_rateio(session_factory, draft)


def _open_dialog(
    session_factory: SessionFactory, prompts: GroupPromptRecorder, part_index: int
) -> ExpenseDialog:
    expense = expenses_of(session_factory)[part_index]
    installment = installments_of(session_factory, expense.id)[0]
    return ExpenseDialog(
        session_factory,
        installment_id=installment.id,
        confirm_all=prompts.confirm_all,
        confirm_group=prompts.confirm_group,
        ask_scope=prompts.ask_scope,
        notify_skipped=prompts.notify_skipped,
    )


def test_dialog_asks_the_group_confirmation_instead_of_the_plan_one(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _create_rateio(session_factory)
    prompts = GroupPromptRecorder()
    dialog = _open_dialog(session_factory, prompts, 1)

    dialog.name_edit.setText("Geladeira nova")
    dialog.on_accept()

    assert prompts.calls == ["confirm_group"]
    assert prompts.group_sizes == [3]
    assert {p.name for p in expenses_of(session_factory)} == {"Geladeira nova"}


def test_dialog_group_confirmation_also_covers_a_unique_payment(
    qt_app: object, session_factory: SessionFactory
) -> None:
    refs = seed_rateio_refs(session_factory)
    save_rateio(
        session_factory,
        rateio_draft(refs, debtors=["richard"], name="Luz", method="boleto"),
    )
    prompts = GroupPromptRecorder()
    dialog = _open_dialog(session_factory, prompts, 0)

    dialog.name_edit.setText("Luz de dezembro")
    dialog.on_accept()

    assert prompts.calls == ["confirm_group"]
    assert {p.name for p in expenses_of(session_factory)} == {"Luz de dezembro"}


def test_declining_the_group_confirmation_saves_nothing(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _create_rateio(session_factory)
    prompts = GroupPromptRecorder(group_answer=False)
    dialog = _open_dialog(session_factory, prompts, 0)

    dialog.name_edit.setText("Geladeira nova")
    dialog.on_accept()

    assert {p.name for p in expenses_of(session_factory)} == {"Geladeira"}
