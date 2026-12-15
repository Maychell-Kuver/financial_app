"""InstallmentRepository — persistence for installments with ISO date mapping."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.domain import Installment

from db.models import Expense as ExpenseModel
from db.models import Installment as InstallmentModel
from db.models import Payment as PaymentModel
from db.repositories._mappers import installment_to_model, model_to_installment
from db.repositories.errors import RecordNotFoundError


class InstallmentRepository:
    """CRUD and per-expense listing for installments."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, installment: Installment) -> Installment:
        """Insert an installment (ISO due_date) and return it with its id."""
        model = installment_to_model(installment)
        self._session.add(model)
        self._session.flush()
        return model_to_installment(model)

    def get(self, installment_id: int) -> Installment | None:
        """Return the domain Installment (due_date as date), or None."""
        model = self._session.get(InstallmentModel, installment_id)
        return model_to_installment(model) if model is not None else None

    def update(self, installment: Installment) -> Installment:
        """Rewrite amount, due_date and competence of an existing installment.

        The edit flow changes one installment's value or due date in place so
        its id and its payments survive. ``expense_id`` and ``number`` never
        change here.

        Raises:
            RecordNotFoundError: installment.id is None or no row has that id.
        """
        model = self._require_model(installment.id)
        updated = installment_to_model(installment)
        model.amount = updated.amount
        model.due_date = updated.due_date
        model.reference_month = updated.reference_month
        model.reference_year = updated.reference_year
        self._session.flush()
        return model_to_installment(model)

    def _require_model(self, installment_id: int | None) -> InstallmentModel:
        """Return the row for an id or raise RecordNotFoundError."""
        model = (
            self._session.get(InstallmentModel, installment_id)
            if installment_id is not None
            else None
        )
        if model is None:
            raise RecordNotFoundError(
                "installment", installment_id if installment_id else -1
            )
        return model

    def delete(self, installment_id: int) -> None:
        """Delete one installment row (its payments must be gone already).

        Raises:
            RecordNotFoundError: no installment has that id.
        """
        self._session.delete(self._require_model(installment_id))
        self._session.flush()

    def delete_by_expense(self, expense_id: int) -> int:
        """Delete every installment of an expense; return how many were removed."""
        removed = (
            self._session.query(InstallmentModel)
            .filter(InstallmentModel.expense_id == expense_id)
            .delete(synchronize_session=False)
        )
        self._session.flush()
        return int(removed)

    def renumber(self, installment_id: int, number: int) -> None:
        """Change only the plan position of an installment.

        Used after a deletion so the survivors stay numbered 1..N.

        Raises:
            RecordNotFoundError: no installment has that id.
        """
        self._require_model(installment_id).number = number
        self._session.flush()

    def list_by_expense(self, expense_id: int) -> list[Installment]:
        """Return every installment belonging to the given expense."""
        rows = (
            self._session.query(InstallmentModel)
            .filter(InstallmentModel.expense_id == expense_id)
            .all()
        )
        return [model_to_installment(row) for row in rows]

    def list_by_due_period(self, year: int, month: int) -> list[Installment]:
        """Return every installment whose due_date falls in the (year, month).

        ``due_date`` is stored as an ISO string ('YYYY-MM-DD'), so a prefix
        filter ('YYYY-MM-%') selects the period without date parsing in SQL.
        Results are ordered by due_date then installment number so the table
        reads chronologically within a month.
        """
        prefix = f"{year:04d}-{month:02d}-"
        rows = (
            self._session.query(InstallmentModel)
            .filter(InstallmentModel.due_date.like(f"{prefix}%"))
            .order_by(InstallmentModel.due_date, InstallmentModel.number)
            .all()
        )
        return [model_to_installment(row) for row in rows]

    def list_open_creditor_installments(self) -> list[Installment]:
        """Return the unpaid installments of expenses that have a creditor.

        An installment is open while its payments sum to less than its amount,
        whatever its month. Backs the "Em aberto" report. Ordered by due date
        then number.

        Example: ``repo.list_open_creditor_installments()``.
        """
        paid = (
            select(func.coalesce(func.sum(PaymentModel.amount), 0))
            .where(PaymentModel.installment_id == InstallmentModel.id)
            .scalar_subquery()
        )
        rows = (
            self._session.query(InstallmentModel)
            .join(ExpenseModel, ExpenseModel.id == InstallmentModel.expense_id)
            .filter(ExpenseModel.creditor_id.is_not(None), InstallmentModel.amount > paid)
            .order_by(InstallmentModel.due_date, InstallmentModel.number)
            .all()
        )
        return [model_to_installment(row) for row in rows]

    def list_by_reference_period(self, year: int, month: int) -> list[Installment]:
        """Return every installment whose competence is the (year, month).

        Competence (``reference_year``/``reference_month``) is independent of
        ``due_date``: a credit purchase closing after the card's closing day
        is listed in its purchase month even though it is due later.
        Results are ordered by due_date then installment number.

        Example: ``repo.list_by_reference_period(2026, 11)``.
        """
        rows = (
            self._session.query(InstallmentModel)
            .filter(
                InstallmentModel.reference_year == year,
                InstallmentModel.reference_month == month,
            )
            .order_by(InstallmentModel.due_date, InstallmentModel.number)
            .all()
        )
        return [model_to_installment(row) for row in rows]
