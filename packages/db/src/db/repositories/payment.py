"""PaymentRepository — persistence for payments and per-installment totals."""

from sqlalchemy import func
from sqlalchemy.orm import Session

from core.domain import Payment

from db.models import Payment as PaymentModel
from db.repositories._mappers import model_to_payment, payment_to_model


class PaymentRepository:
    """CRUD, total-paid aggregation, and listing for payments."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, payment: Payment) -> Payment:
        """Insert a payment (ISO date) and return it with its generated id."""
        model = payment_to_model(payment)
        self._session.add(model)
        self._session.flush()
        return model_to_payment(model)

    def total_paid_for_installment(self, installment_id: int) -> int:
        """Return the summed amount paid for an installment (0 if none).

        COALESCE expresses the "no payments means zero" rule in SQL, avoiding a
        None check in Python.
        """
        total = (
            self._session.query(func.coalesce(func.sum(PaymentModel.amount), 0))
            .filter(PaymentModel.installment_id == installment_id)
            .scalar()
        )
        return int(total)

    def list_by_installment(self, installment_id: int) -> list[Payment]:
        """Return every payment belonging to the given installment."""
        rows = (
            self._session.query(PaymentModel)
            .filter(PaymentModel.installment_id == installment_id)
            .all()
        )
        return [model_to_payment(row) for row in rows]
