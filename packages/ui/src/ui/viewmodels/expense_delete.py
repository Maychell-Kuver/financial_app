"""ExpenseDeleteViewModel: delete an expense, a plan tail or a recurring series.

The user clicks one installment row, so the unit it starts from is an installment
and its parent expense. What goes away depends on the kind of expense:

* single: the expense, its installment and its payments;
* plan (more than one installment): the clicked installment, it and the
  following ones, or all of them, per the scope the user picks. Survivors are
  renumbered 1..N and the expense count and total are recalculated;
* recurring (``recurrence_id`` set): only that month, or that month and the
  following ones of the same series.

A rateio always goes as a whole: every part of the clicked expense's group is
affected the same way. Payments of deleted installments are deleted too; the
dialog warns first when some of them were not registered automatically.
"""

from dataclasses import dataclass, field, replace
from typing import Literal, get_args

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Expense, Installment
from core.services.expense_delete import DeleteScope, DeletionPlan, plan_deletion

from db.repositories import (
    ExpenseRepository,
    InstallmentRepository,
    PaymentRepository,
)
from db.repositories.errors import RecordNotFoundError

from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_protection import protected_installment_ids

DeleteKind = Literal["single", "plan", "recurring"]

_FAILURE = (
    "Não foi possível apagar o gasto: falha ao gravar no banco de dados."
    " Nenhuma alteração foi aplicada. Tente novamente."
)


@dataclass(frozen=True)
class DeleteInfo:
    """What a deletion would do, for the questions the window asks first.

    ``parts`` is the size of the clicked expense's rateio (1 when alone);
    ``affected_installments`` and ``paid_installments`` (payments the
    auto-payment rule does not explain) are counted over every affected part.
    """

    kind: DeleteKind
    parts: int
    affected_installments: int
    paid_installments: int


@dataclass
class DeleteResult:
    """Outcome of a deletion; ``removed_expenses`` counts deleted expense rows."""

    ok: bool
    errors: list[str] = field(default_factory=list)
    removed_expenses: int = 0


@dataclass(frozen=True)
class _Resolved:
    """One affected expense with its installments and what happens to them."""

    expense: Expense
    installments: list[Installment]
    plan: DeletionPlan


def _kind_of(expense: Expense) -> DeleteKind:
    """Recurring beats plan: a series member keeps its link even if edited."""
    if expense.recurrence_id is not None:
        return "recurring"
    return "plan" if expense.total_installments > 1 else "single"


def _scope_error(kind: DeleteKind, scope: str) -> str | None:
    """Reject a scope the kind of expense does not offer, naming the value."""
    if scope not in get_args(DeleteScope):
        return f"Escopo de exclusão inválido: {scope!r}."
    if kind == "recurring" and scope == "all":
        return (
            f"Escopo {scope!r} não existe para gasto recorrente."
            " Use 'only_this' ou 'this_and_following'."
        )
    return None


def _load_clicked(session: Session, installment_id: int) -> tuple[Expense, Installment]:
    """Read the clicked installment and its expense, raising when either is missing."""
    installment = InstallmentRepository(session).get(installment_id)
    if installment is None:
        raise RecordNotFoundError("installment", installment_id)
    expense = ExpenseRepository(session).get(installment.expense_id)
    if expense is None:
        raise RecordNotFoundError("expense", installment.expense_id)
    return expense, installment


def _with_group(session: Session, expenses: list[Expense]) -> list[Expense]:
    """The expenses plus every other part of their rateios, once each, by id."""
    repo = ExpenseRepository(session)
    found = {e.id: e for e in expenses}
    for expense in expenses:
        if expense.group_id is not None:
            found.update({p.id: p for p in repo.list_by_group_id(expense.group_id)})
    return [found[expense_id] for expense_id in sorted(found, key=lambda i: i or 0)]


def _affected_expenses(
    session: Session, clicked: Expense, kind: DeleteKind, scope: DeleteScope
) -> list[Expense]:
    """The expenses a deletion reaches: the rateio, or the rest of the series."""
    if kind == "recurring" and scope == "this_and_following":
        series = ExpenseRepository(session).list_by_recurrence_id(clicked.recurrence_id or 0)
        since = (clicked.ref_year, clicked.ref_month)
        return _with_group(session, [e for e in series if (e.ref_year, e.ref_month) >= since])
    return _with_group(session, [clicked])


def _matching(installments: list[Installment], number: int) -> Installment:
    """The installment with the clicked plan position (rateio parts line up)."""
    return next((i for i in installments if i.number == number), installments[0])


def _plan_of(
    installments: list[Installment], clicked: Installment, kind: DeleteKind, scope: DeleteScope
) -> DeletionPlan:
    """Only a plan is cut by scope; any other expense goes away whole."""
    if not installments:
        return DeletionPlan((), (), 0, 0, True)
    chosen = _matching(installments, clicked.number)
    return plan_deletion(installments, chosen.id or 0, scope if kind == "plan" else "all")


def _resolve(
    session: Session, installment_id: int, scope: DeleteScope
) -> tuple[DeleteKind, int, list[_Resolved]]:
    """Work out the kind, the rateio size and what happens to each affected expense."""
    clicked_expense, clicked = _load_clicked(session, installment_id)
    kind = _kind_of(clicked_expense)
    parts = len(_with_group(session, [clicked_expense]))
    repo = InstallmentRepository(session)
    resolved = []
    for expense in _affected_expenses(session, clicked_expense, kind, scope):
        installments = repo.list_by_expense(expense.id or 0)
        resolved.append(
            _Resolved(expense, installments, _plan_of(installments, clicked, kind, scope))
        )
    return kind, parts, resolved


def _paid_count(session: Session, resolved: list[_Resolved]) -> int:
    """Affected installments holding payments the auto-payment rule does not explain."""
    total = 0
    for item in resolved:
        protected = protected_installment_ids(session, item.expense, item.installments)
        total += len(protected & set(item.plan.delete_installment_ids))
    return total


def _remove_installments(session: Session, installment_ids: tuple[int, ...]) -> None:
    """Delete payments then installments, the order the foreign keys require."""
    payments = PaymentRepository(session)
    installments = InstallmentRepository(session)
    for installment_id in installment_ids:
        payments.delete_by_installment(installment_id)
        installments.delete(installment_id)


def _settle_expense(session: Session, item: _Resolved) -> int:
    """Delete the emptied expense or renumber and re-total it; 1 when deleted."""
    expenses = ExpenseRepository(session)
    if item.plan.delete_expense:
        expenses.delete(item.expense.id or 0)
        return 1
    installments = InstallmentRepository(session)
    for installment_id, number in item.plan.renumber:
        installments.renumber(installment_id, number)
    expenses.update(
        replace(
            item.expense,
            total_installments=item.plan.total_installments,
            total_amount=item.plan.total_amount,
        )
    )
    return 0


def _apply(session: Session, resolved: list[_Resolved]) -> int:
    """Carry out every plan; return how many expense rows were deleted."""
    removed = 0
    for item in resolved:
        _remove_installments(session, item.plan.delete_installment_ids)
        removed += _settle_expense(session, item)
    return removed


class ExpenseDeleteViewModel:
    """Describe and apply the deletion of one clicked installment (see module docstring)."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def describe(
        self, installment_id: int, scope: DeleteScope = "only_this"
    ) -> DeleteInfo:
        """Say what deleting with ``scope`` would reach, without writing anything.

        Example:
            >>> vm.describe(installment_id, "this_and_following").affected_installments
            3

        Raises:
            RecordNotFoundError: no installment (or parent expense) has that id.
            ValueError: ``scope`` is not offered for this kind of expense.
        """
        with unit_of_work(self._session_factory) as session:
            kind, parts, resolved = _resolve_checked(session, installment_id, scope)
            affected = sum(len(item.plan.delete_installment_ids) for item in resolved)
            return DeleteInfo(kind, parts, affected, _paid_count(session, resolved))

    def delete(self, installment_id: int, scope: DeleteScope) -> DeleteResult:
        """Delete in one transaction; a failure leaves the database untouched.

        Example:
            >>> vm.delete(installment_id, "only_this").ok
            True
        """
        try:
            with unit_of_work(self._session_factory) as session:
                _kind, _parts, resolved = _resolve_checked(session, installment_id, scope)
                return DeleteResult(ok=True, removed_expenses=_apply(session, resolved))
        except RecordNotFoundError:
            return DeleteResult(ok=False, errors=[_not_found(installment_id)])
        except ValueError as error:
            return DeleteResult(ok=False, errors=[str(error)])
        except SQLAlchemyError:
            return DeleteResult(ok=False, errors=[_FAILURE])


def _not_found(installment_id: int) -> str:
    """pt-BR message naming the installment that no longer exists."""
    return f"Parcela não encontrada: {installment_id}. O gasto já foi apagado ou não existe."


def _resolve_checked(
    session: Session, installment_id: int, scope: DeleteScope
) -> tuple[DeleteKind, int, list[_Resolved]]:
    """``_resolve`` after rejecting a scope the clicked expense does not offer."""
    clicked, _installment = _load_clicked(session, installment_id)
    error = _scope_error(_kind_of(clicked), scope)
    if error is not None:
        raise ValueError(error)
    return _resolve(session, installment_id, scope)
