"""Which installments carry payments the app did not register by itself.

Shared by the edit and the delete flows: both treat a payment that the
auto-payment rule cannot explain (a manual or partial one) as the user's own
record, and warn or protect it.
"""

from sqlalchemy.orm import Session

from core.domain import Expense, Installment
from core.services.auto_payment import is_auto_paid

from db.repositories import PaymentMethodRepository, PaymentRepository


def reference_of(installment: Installment) -> tuple[int, int]:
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
        reference_of(installment),
        (expense.ref_month, expense.ref_year),
    )


def _method_types(session: Session) -> dict[int, str]:
    """Payment method id -> type, used to read the expense's method type."""
    return {mid: kind for mid, _name, kind in PaymentMethodRepository(session).list_all()}


def protected_installment_ids(
    session: Session, expense: Expense, installments: list[Installment]
) -> frozenset[int]:
    """Ids of installments with payments the auto-payment rule does not explain.

    Example:
        >>> protected_installment_ids(session, expense, installments)  # doctest: +SKIP
        frozenset({12})
    """
    method_type = _method_types(session).get(expense.payment_method_id, "")
    paid = PaymentRepository(session).total_paid_for_installments(
        [i.id for i in installments if i.id is not None]
    )
    return frozenset(
        i.id
        for i in installments
        if i.id is not None
        and paid.get(i.id, 0) > 0
        and not _explained_by_auto_payment(expense, method_type, i)
    )
