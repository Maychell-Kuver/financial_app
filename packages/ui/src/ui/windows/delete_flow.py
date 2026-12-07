"""DeleteFlow: the questions and the deletion behind "Apagar gasto".

Order: describe the expense, ask what to delete (a plain confirmation for a
single expense, the scope for a plan or a recurring series), warn when payments
registered by hand would go too, then delete. Any "no" stops before anything is
written. The window only reloads when ``run`` says something changed.
"""

from typing import Protocol

from sqlalchemy.orm import Session, sessionmaker

from core.services.expense_delete import DeleteScope

from db.repositories.errors import RecordNotFoundError

from ui.viewmodels.expense_delete import DeleteInfo, ExpenseDeleteViewModel


class DeleteQuestions(Protocol):
    """The questions the flow asks; ``DeletePrompts`` is the real implementation."""

    def ask_scope(self, kind: str, parts: int) -> DeleteScope | None: ...

    def confirm(self, parts: int) -> bool: ...

    def confirm_paid(self, paid_installments: int) -> bool: ...

    def show_errors(self, errors: list[str]) -> None: ...


class DeleteFlow:
    """Runs the delete questions and the deletion for one clicked installment."""

    def __init__(
        self, session_factory: sessionmaker[Session], questions: DeleteQuestions
    ) -> None:
        self._viewmodel = ExpenseDeleteViewModel(session_factory)
        self._questions = questions

    def run(self, installment_id: int) -> bool:
        """Return True when the table must reload (something changed or is stale).

        Example:
            >>> DeleteFlow(session_factory, DeletePrompts(window)).run(12)
            True
        """
        try:
            info = self._viewmodel.describe(installment_id)
        except RecordNotFoundError:
            self._questions.show_errors(["Este gasto não existe mais."])
            return True
        scope = self._choose_scope(info)
        if scope is None or not self._payments_accepted(installment_id, scope):
            return False
        return self._delete(installment_id, scope)

    def _choose_scope(self, info: DeleteInfo) -> DeleteScope | None:
        """A single expense only needs a yes; the others ask what to delete."""
        if info.kind == "single":
            return "only_this" if self._questions.confirm(info.parts) else None
        return self._questions.ask_scope(info.kind, info.parts)

    def _payments_accepted(self, installment_id: int, scope: DeleteScope) -> bool:
        """Ask the extra confirmation when hand-made payments would be deleted."""
        paid = self._viewmodel.describe(installment_id, scope).paid_installments
        return paid == 0 or self._questions.confirm_paid(paid)

    def _delete(self, installment_id: int, scope: DeleteScope) -> bool:
        result = self._viewmodel.delete(installment_id, scope)
        if not result.ok:
            self._questions.show_errors(result.errors)
        return result.ok
