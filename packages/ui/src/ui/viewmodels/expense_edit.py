"""ExpenseEditViewModel: edit one installment of a saved expense (Qt-free).

The user double-clicks a table row, so the unit being edited is an installment
and its parent expense. Fields split in two kinds:

* expense fields (name, person, category, payment method, modality, debtor,
  purchase date) always apply to the whole expense;
* installment fields (amount, due date) apply to the clicked installment or to
  it and the following ones, per the scope the user picks.

Installments paid by hand (or partially) are protected: their amount and due
date never change and the result lists them. Automatic payments (cash, Vale,
debit, Pix) are re-registered so they follow the new amount and method.

The status (Pago / Pendente) chosen in the dialog is applied last and only to
the clicked installment.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Expense, ExpenseItem, Installment, Payment
from core.services.auto_payment import is_auto_paid
from core.services.expense_edit import (
    EditPlan,
    EditScope,
    InstallmentChange,
    plan_installment_edit,
)

from db.repositories import (
    ExpenseItemRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentRepository,
)
from db.repositories.errors import RecordNotFoundError

from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel
from ui.viewmodels.expense_items_form import check_items_references
from ui.viewmodels.expense_people_check import check_people
from ui.viewmodels.expense_protection import protected_installment_ids, reference_of
from ui.viewmodels.installment_payment import reopen_installment, settle_installment

_SAVE_FAILURE = (
    "Não foi possível salvar a alteração: falha ao gravar no banco de dados."
    " Nenhuma alteração foi aplicada. Verifique os dados e tente novamente."
)


@dataclass(frozen=True)
class EditTarget:
    """The expense and the clicked installment an edit starts from."""

    expense: Expense
    installment: Installment
    # Parts of the rateio the expense belongs to (itself included); 1 when alone.
    group_size: int = 1
    # Items of a detailed purchase (empty for a simple one).
    items: tuple[ExpenseItem, ...] = ()
    # True when the clicked installment is fully paid (the dialog's Status field).
    paid: bool = False

    @property
    def is_plan(self) -> bool:
        """True when the expense is paid in more than one installment."""
        return self.expense.total_installments > 1


@dataclass(frozen=True)
class EditChanges:
    """Which kinds of field a draft changes relative to the stored data."""

    expense_fields: bool
    installment_fields: bool


@dataclass
class EditResult:
    """Outcome of an edit; ``skipped_numbers`` are protected installments left as is."""

    ok: bool
    errors: list[str] = field(default_factory=list)
    skipped_numbers: list[int] = field(default_factory=list)


def entered_amount(draft: ExpenseDraft) -> int:
    """Centavos typed for the clicked installment (the dialog sends value x N)."""
    return draft.total_amount // max(draft.total_installments, 1)


def _expense_fields_changed(expense: Expense, draft: ExpenseDraft) -> bool:
    """Compare the expense-level fields of the draft with the stored expense."""
    return (
        draft.name != expense.name
        or draft.person_id != expense.person_id
        or draft.category_id != expense.category_id
        or draft.payment_method_id != expense.payment_method_id
        or draft.modality != expense.modality
        or draft.debtor_id != expense.debtor_id
        or draft.purchase_date != expense.purchase_date
    )


def _installment_fields_changed(installment: Installment, draft: ExpenseDraft) -> bool:
    """Compare amount and due date of the draft with the clicked installment."""
    return (
        entered_amount(draft) != installment.amount
        or draft.user_due_date != installment.due_date
    )


def _is_credit(draft: ExpenseDraft) -> bool:
    """Credit-card purchases keep their competence when the due date moves."""
    return draft.payment_method_type == "card" and draft.modality != "debit"


class ExpenseEditViewModel:
    """Load, classify and save the edit of one installment (see module docstring)."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        today: Callable[[], date] = date.today,
    ) -> None:
        """``today`` dates the payment of a status set to Pago (injected in tests)."""
        self._session_factory = session_factory
        self._today = today

    def load(self, installment_id: int) -> EditTarget:
        """Return the clicked installment with its expense.

        Raises:
            RecordNotFoundError: no installment (or parent expense) has that id.
        """
        with unit_of_work(self._session_factory) as session:
            return _load_target(session, installment_id)

    def classify(self, target: EditTarget, draft: ExpenseDraft) -> EditChanges:
        """Tell which kinds of field the draft changes (decides the questions)."""
        return EditChanges(
            expense_fields=_expense_fields_changed(target.expense, draft),
            installment_fields=_installment_fields_changed(target.installment, draft),
        )

    def validate(self, installment_id: int, draft: ExpenseDraft) -> list[str]:
        """Return the pt-BR errors ``save`` would report; empty means valid.

        Lets the dialog show problems before it asks the scope questions.
        """
        with unit_of_work(self._session_factory) as session:
            target = _load_target(session, installment_id)
            return _validation_errors(session, target, draft)

    def save(
        self,
        installment_id: int,
        draft: ExpenseDraft,
        scope: EditScope = "only_this",
        paid: bool | None = None,
    ) -> EditResult:
        """Validate and apply the edit in one transaction.

        ``scope`` only matters for an installment plan; a unique payment always
        edits its only installment. ``paid`` sets the clicked installment's
        status (True = Pago today, False = Pendente) whatever the scope; None
        keeps it. Returns ``EditResult(ok=False, errors=...)`` without writing
        anything when the draft is invalid.

        Example:
            >>> vm.save(12, draft, paid=True).ok
            True
        """
        try:
            with unit_of_work(self._session_factory) as session:
                result = _apply_edit(session, installment_id, draft, scope)
                if result.ok:
                    _apply_status(session, installment_id, paid, self._today())
                return result
        except SQLAlchemyError:
            return EditResult(ok=False, errors=[_SAVE_FAILURE])


def _load_target(session: Session, installment_id: int) -> EditTarget:
    """Read the installment and its expense, raising when either is missing."""
    installment = InstallmentRepository(session).get(installment_id)
    if installment is None:
        raise RecordNotFoundError("installment", installment_id)
    expense = ExpenseRepository(session).get(installment.expense_id)
    if expense is None:
        raise RecordNotFoundError("expense", installment.expense_id)
    items = tuple(ExpenseItemRepository(session).list_by_expense(expense.id or 0))
    paid = PaymentRepository(session).total_paid_for_installment(installment_id)
    return EditTarget(
        expense, installment, _group_size(session, expense), items,
        paid=paid >= installment.amount,
    )


def _apply_status(
    session: Session, installment_id: int, paid: bool | None, paid_on: date
) -> None:
    """Give the clicked installment the status chosen in the dialog.

    Runs after the edit, so the automatic-payment resync cannot undo it; only
    the clicked installment changes, even with the "this and following" scope.
    """
    if paid is None:
        return
    if paid:
        settle_installment(session, installment_id, paid_on)
        return
    reopen_installment(session, installment_id)


def _group_size(session: Session, expense: Expense) -> int:
    """How many parts share the expense's rateio; 1 for an ungrouped expense."""
    if expense.group_id is None:
        return 1
    return len(ExpenseRepository(session).list_by_group_id(expense.group_id))


def _owner_clash_errors(
    session: Session, target: EditTarget, draft: ExpenseDraft
) -> list[str]:
    """Reject a new owner who is already a debtor in another part of the rateio.

    The owner is shared by every part, so the change would make that person owner
    and debtor of the same bill (the rule ``check_people`` enforces on creation).
    """
    group_id = target.expense.group_id
    if group_id is None or draft.person_id == target.expense.person_id:
        return []
    parts = ExpenseRepository(session).list_by_group_id(group_id)
    if not any(part.debtor_id == draft.person_id for part in parts):
        return []
    return [f"Dono e devedor não podem ser a mesma pessoa: {draft.person_id}."]


def _validation_errors(
    session: Session, target: EditTarget, draft: ExpenseDraft
) -> list[str]:
    """Creation rules on the draft, a required due date and people when changed."""
    shape = replace(draft, current_installment=1, recurrence_months=0)
    errors = ExpenseFormViewModel().validate(shape)
    if draft.user_due_date is None:
        errors.append(
            "Data de vencimento obrigatória:"
            f" informe o vencimento da parcela {target.installment.number}."
        )
    if _people_changed(target.expense, draft):
        errors.extend(check_people(session, draft))
    errors.extend(_owner_clash_errors(session, target, draft))
    errors.extend(check_items_references(session, draft))
    return errors


def _people_changed(expense: Expense, draft: ExpenseDraft) -> bool:
    """People rules only run when owner, debtor or category changed.

    A person deactivated after the expense was saved must not block editing
    an unrelated field of that old expense.
    """
    return (
        draft.person_id != expense.person_id
        or draft.debtor_id != expense.debtor_id
        or draft.category_id != expense.category_id
    )


def _protected_ids(
    session: Session, target: EditTarget, installments: list[Installment]
) -> frozenset[int]:
    """Ids of installments with payments the auto-payment rule does not explain."""
    return protected_installment_ids(session, target.expense, installments)


def _apply_edit(
    session: Session, installment_id: int, draft: ExpenseDraft, scope: EditScope
) -> EditResult:
    """Validate, plan and persist one edit inside the caller's transaction."""
    target = _load_target(session, installment_id)
    errors = _validation_errors(session, target, draft)
    if errors:
        return EditResult(ok=False, errors=errors)
    installments = InstallmentRepository(session).list_by_expense(target.expense.id)
    protected = _protected_ids(session, target, installments)
    plan = _plan_for(target, installments, draft, scope, protected)
    expense = _updated_expense(target, draft, plan)
    ExpenseRepository(session).update(expense)
    _replace_items(session, target, draft)
    _write_changes(session, plan.changes)
    _resync_payments(session, target, draft, expense, installments, protected, plan)
    _propagate_to_group(session, target, draft, expense, installments, plan)
    return EditResult(ok=True, skipped_numbers=list(plan.skipped_numbers))


def _replace_items(session: Session, target: EditTarget, draft: ExpenseDraft) -> None:
    """Swap the items of the edited expense when the form is in detailed mode.

    Only the clicked expense is touched: in a rateio each part keeps the items
    it was given, since a part's items add up to that part's own total.
    """
    if draft.detailed:
        ExpenseItemRepository(session).replace_for_expense(
            target.expense.id or 0, draft.items
        )


def _propagate_to_group(
    session: Session,
    target: EditTarget,
    draft: ExpenseDraft,
    edited: Expense,
    installments: list[Installment],
    plan: EditPlan,
) -> None:
    """Copy the shared fields and the moved due dates to the other rateio parts.

    Debtor, amounts and totals stay individual: each part is one person's share.
    Only due dates that actually moved are copied (matched by installment number),
    so an amount-only edit never rewrites the other parts' dates.
    """
    group_id = target.expense.group_id
    if group_id is None:
        return
    old_due = {i.number: i.due_date for i in installments}
    moved = [c for c in plan.changes if c.due_date != old_due[c.number]]
    for sibling in ExpenseRepository(session).list_by_group_id(group_id):
        if sibling.id != edited.id:
            _sync_sibling(session, sibling, draft, edited, moved)


def _shared_fields_of(sibling: Expense, edited: Expense) -> Expense:
    """The sibling carrying the edited expense's shared fields.

    A unique payment's competence follows its installment, so it is shared too;
    a plan keeps the competence it was created with.
    """
    unique = edited.total_installments == 1
    return replace(
        sibling,
        name=edited.name,
        person_id=edited.person_id,
        category_id=edited.category_id,
        payment_method_id=edited.payment_method_id,
        modality=edited.modality,
        purchase_date=edited.purchase_date,
        ref_month=edited.ref_month if unique else sibling.ref_month,
        ref_year=edited.ref_year if unique else sibling.ref_year,
    )


def _moved_due_dates(
    installments: list[Installment],
    moved: list[InstallmentChange],
    protected: frozenset[int],
) -> tuple[InstallmentChange, ...]:
    """Sibling changes that move its unprotected installments to the new dates."""
    by_number = {i.number: i for i in installments}
    return tuple(
        replace(change, installment_id=found.id or 0, amount=found.amount)
        for change in moved
        if (found := by_number.get(change.number)) is not None
        and found.id not in protected
    )


def _sync_sibling(
    session: Session,
    sibling: Expense,
    draft: ExpenseDraft,
    edited: Expense,
    moved: list[InstallmentChange],
) -> None:
    """Apply the shared edit to one sibling and re-register its automatic payments."""
    updated = _shared_fields_of(sibling, edited)
    ExpenseRepository(session).update(updated)
    installments = InstallmentRepository(session).list_by_expense(sibling.id or 0)
    if not installments:
        return
    sibling_target = EditTarget(sibling, installments[0])
    protected = _protected_ids(session, sibling_target, installments)
    changes = _moved_due_dates(installments, moved, protected)
    _write_changes(session, changes)
    plan = EditPlan(changes, (), updated.total_amount)
    _resync_payments(session, sibling_target, draft, updated, installments, protected, plan)


def _plan_for(
    target: EditTarget,
    installments: list[Installment],
    draft: ExpenseDraft,
    scope: EditScope,
    protected: frozenset[int],
) -> EditPlan:
    """Plan the installment changes; a unique payment always edits only itself."""
    assert draft.user_due_date is not None  # checked by _validation_errors
    return plan_installment_edit(
        installments,
        clicked_id=target.installment.id or 0,
        new_amount=entered_amount(draft),
        new_due_date=draft.user_due_date,
        scope=scope if target.is_plan else "only_this",
        protected_ids=protected,
        total_amount=target.expense.total_amount,
        follow_due_month=not _is_credit(draft),
    )


def _updated_expense(target: EditTarget, draft: ExpenseDraft, plan: EditPlan) -> Expense:
    """The expense with the draft's expense fields and the planned total.

    A unique payment's competence follows its (possibly moved) installment; a
    plan keeps the expense competence it was created with.
    """
    month, year = target.expense.ref_month, target.expense.ref_year
    if not target.is_plan and plan.changes:
        month, year = plan.changes[0].reference_month, plan.changes[0].reference_year
    return replace(
        target.expense,
        name=draft.name,
        person_id=draft.person_id,
        category_id=draft.category_id,
        payment_method_id=draft.payment_method_id,
        modality=draft.modality,
        debtor_id=draft.debtor_id,
        creditor_id=draft.creditor_id,
        purchase_date=draft.purchase_date,
        total_amount=plan.total_amount,
        ref_month=month,
        ref_year=year,
    )


def _write_changes(session: Session, changes: tuple[InstallmentChange, ...]) -> None:
    """Rewrite amount, due date and competence of every planned installment."""
    repo = InstallmentRepository(session)
    for change in changes:
        current = repo.get(change.installment_id)
        assert current is not None  # came from list_by_expense in this session
        repo.update(
            replace(
                current,
                amount=change.amount,
                due_date=change.due_date,
                reference_month=change.reference_month,
                reference_year=change.reference_year,
            )
        )


def _payment_config_changed(target: EditTarget, draft: ExpenseDraft) -> bool:
    """Method, modality or purchase date decide the automatic payment."""
    expense = target.expense
    return (
        draft.payment_method_id != expense.payment_method_id
        or draft.modality != expense.modality
        or draft.purchase_date != expense.purchase_date
    )


def _resync_payments(
    session: Session,
    target: EditTarget,
    draft: ExpenseDraft,
    expense: Expense,
    installments: list[Installment],
    protected: frozenset[int],
    plan: EditPlan,
) -> None:
    """Re-register the automatic payment of every unprotected affected installment."""
    changed = {c.installment_id for c in plan.changes}
    everyone = {i.id for i in installments if i.id is not None}
    affected = (everyone if _payment_config_changed(target, draft) else changed) - protected
    repo = InstallmentRepository(session)
    for installment_id in sorted(affected):
        current = repo.get(installment_id)
        assert current is not None  # same session as list_by_expense
        _register_auto_payment(session, draft, expense, current)


def _register_auto_payment(
    session: Session, draft: ExpenseDraft, expense: Expense, installment: Installment
) -> None:
    """Drop the stale payment, then pay in full when the method settles at once."""
    payments = PaymentRepository(session)
    payments.delete_by_installment(installment.id or 0)
    paid = is_auto_paid(
        draft.payment_method_type,
        expense.modality,
        expense.total_installments,
        reference_of(installment),
        (expense.ref_month, expense.ref_year),
    )
    if not paid:
        return
    payments.add(
        Payment(
            installment_id=installment.id or 0,
            date=expense.purchase_date or installment.due_date,
            amount=installment.amount,
        )
    )
