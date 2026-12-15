"""InstallmentPaymentViewModel — give the baixa on an installment, and undo it.

``mark_paid`` registers one payment for the installment's open balance (the
whole installment when nothing was paid yet); ``undo_paid`` removes the
payments of an installment so it is open again. Partial payments are out of
scope. Qt-free; persistence only through ``db.repositories``.
"""

from collections.abc import Callable
from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from core.services.installment_payment import AlreadyPaidError, pay_in_full
from db.repositories import (
    InstallmentRepository,
    PaymentRepository,
    RecordNotFoundError,
)
from ui.dto import PaymentActionResult
from ui.unit_of_work import unit_of_work

_NOT_FOUND = "Parcela não encontrada (id {id})."
_ALREADY_PAID = "A parcela {id} já está paga."
_NOTHING_TO_UNDO = "A parcela {id} não tem pagamento para desfazer."
_FAILURE = "Não foi possível alterar o pagamento. Nada foi alterado."


class InstallmentPaymentViewModel:
    """Use cases for marking an installment paid and for undoing it.

    Example:
        >>> vm = InstallmentPaymentViewModel(session_factory)
        >>> vm.mark_paid(12).ok
        True
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        today: Callable[[], date] = date.today,
    ) -> None:
        """``today`` is the default payment date (injected in tests)."""
        self._session_factory = session_factory
        self._today = today

    def mark_paid(
        self, installment_id: int, paid_on: date | None = None
    ) -> PaymentActionResult:
        """Pay the installment's open balance on ``paid_on`` (default: today)."""
        when = paid_on or self._today()
        return self._run(installment_id, lambda s: self._pay(s, installment_id, when))

    def undo_paid(self, installment_id: int) -> PaymentActionResult:
        """Remove the installment's payments, reopening it."""
        return self._run(installment_id, lambda s: self._undo(s, installment_id))

    def _run(
        self, installment_id: int, operation: Callable[[Session], PaymentActionResult]
    ) -> PaymentActionResult:
        """Run ``operation`` in a unit of work; map failures to pt-BR results."""
        try:
            with unit_of_work(self._session_factory) as session:
                return operation(session)
        except RecordNotFoundError:
            return PaymentActionResult(False, _NOT_FOUND.format(id=installment_id))
        except Exception:
            return PaymentActionResult(False, _FAILURE)

    @staticmethod
    def _pay(session: Session, installment_id: int, paid_on: date) -> PaymentActionResult:
        installment = InstallmentRepository(session).get(installment_id)
        if installment is None:
            raise RecordNotFoundError("installment", installment_id)
        payments = PaymentRepository(session)
        total = payments.total_paid_for_installment(installment_id)
        try:
            payment = pay_in_full(installment, total, paid_on)
        except AlreadyPaidError:
            return PaymentActionResult(False, _ALREADY_PAID.format(id=installment_id))
        payments.add(payment)
        return PaymentActionResult(True)

    @staticmethod
    def _undo(session: Session, installment_id: int) -> PaymentActionResult:
        if InstallmentRepository(session).get(installment_id) is None:
            raise RecordNotFoundError("installment", installment_id)
        removed = PaymentRepository(session).delete_by_installment(installment_id)
        if removed == 0:
            return PaymentActionResult(False, _NOTHING_TO_UNDO.format(id=installment_id))
        return PaymentActionResult(True)
