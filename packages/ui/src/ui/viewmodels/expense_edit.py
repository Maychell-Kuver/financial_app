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
"""

from dataclasses import dataclass, field, replace

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Expense, Installment, Payment
from core.services.auto_payment import is_auto_paid
from core.services.expense_edit import (
    EditPlan,
    EditScope,
    InstallmentChange,
    plan_installment_edit,
)

from db.repositories import (
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PaymentRepository,
)
from db.repositories.errors import RecordNotFoundError

from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel
from ui.viewmodels.expense_people_check import check_people

_SAVE_FAILURE = (
    "Não foi possível salvar a alteração: falha ao gravar no banco de dados."
    " Nenhuma alteração foi aplicada. Verifique os dados e tente novamente."
)


@dataclass(frozen=True)
class EditTarget:
    """The expense and the clicked installment an edit starts from."""

    expense: Expense
    installment: Installment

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


def _reference_of(installment: Installment) -> tuple[int, int]:
    """(month, year) competence, falling back to the due date month."""
    return (
        installment.reference_month or installment.due_date.month,
        installment.reference_year or installment.due_date.year,
    )


def _explained_by_auto_payment(
    expense: Expense, method_type: str, installment: Installment
) -> bool:
    """True when the app itself would have registered this installment as paid."""
    return is_auto_paid(
        method_type,
        expense.modality,
        expense.total_installments,
        _reference_of(installment),
        (expense.ref_month, expense.ref_year),
    )


class ExpenseEditViewModel:
    """Load, classify and save the edit of one installment (see module docstring)."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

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
    ) -> EditResult:
        """Validate and apply the edit in one transaction.

        ``scope`` only matters for an installment plan; a unique payment always
        edits its only installment. Returns ``EditResult(ok=False, errors=...)``
        without writing anything when the draft is invalid.
        """
        try:
            with unit_of_work(self._session_factory) as session:
                return _apply_edit(session, installment_id, draft, scope)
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
    return EditTarget(expense, installment)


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


def _method_types(session: Session) -> dict[int, str]:
    """Payment method id -> type, used to read the old method's type."""
    return {mid: kind for mid, _name, kind in PaymentMethodRepository(session).list_all()}


def _protected_ids(
    session: Session, target: EditTarget, installments: list[Installment]
) -> frozenset[int]:
    """Ids of installments with payments the auto-payment rule does not explain."""
    old_type = _method_types(session).get(target.expense.payment_method_id, "")
    paid = PaymentRepository(session).total_paid_for_installments(
        [i.id for i in installments if i.id is not None]
    )
    return frozenset(
        i.id
        for i in installments
        if i.id is not None
        and paid.get(i.id, 0) > 0
        and not _explained_by_auto_payment(target.expense, old_type, i)
    )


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
    _write_changes(session, plan.changes)
    _resync_payments(session, target, draft, expense, installments, protected, plan)
    return EditResult(ok=True, skipped_numbers=list(plan.skipped_numbers))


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
        _reference_of(installment),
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
