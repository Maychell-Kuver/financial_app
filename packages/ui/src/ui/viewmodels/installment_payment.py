"""InstallmentPaymentViewModel — give the baixa on an installment, and undo it.

``mark_paid`` registers one payment for the installment's open balance (the
whole installment when nothing was paid yet); ``undo_paid`` removes the
payments of an installment so it is open again. ``mark_paid_many`` and
``undo_paid_many`` do the same for several installments in one transaction,
skipping the ones that already have the asked status. Partial payments are out
of scope. Qt-free; persistence only through ``db.repositories``.
"""

from collections.abc import Callable, Sequence
from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from core.services.installment_payment import AlreadyPaidError, pay_in_full
from db.repositories import (
    InstallmentRepository,
    PaymentRepository,
    RecordNotFoundError,
)
from ui.dto import BulkPaymentResult, PaymentActionResult
from ui.unit_of_work import unit_of_work

_NOT_FOUND = "Parcela não encontrada (id {id})."
_ALREADY_PAID = "A parcela {id} já está paga."
_NOTHING_TO_UNDO = "A parcela {id} não tem pagamento para desfazer."
_FAILURE = "Não foi possível alterar o pagamento. Nada foi alterado."

# Changes one installment inside the caller's session; False = already had the status.
_StatusChange = Callable[[Session, int], bool]


def settle_installment(session: Session, installment_id: int, paid_on: date) -> bool:
    """Pay the installment's open balance; False when nothing was left to pay.

    Runs inside the caller's session (no commit). Example:
        >>> settle_installment(session, 12, date(2037, 1, 20))
        True

    Raises:
        RecordNotFoundError: no installment has that id.
    """
    installment = InstallmentRepository(session).get(installment_id)
    if installment is None:
        raise RecordNotFoundError("installment", installment_id)
    payments = PaymentRepository(session)
    total = payments.total_paid_for_installment(installment_id)
    try:
        payment = pay_in_full(installment, total, paid_on)
    except AlreadyPaidError:
        return False
    payments.add(payment)
    return True


def reopen_installment(session: Session, installment_id: int) -> bool:
    """Remove the installment's payments; False when it had none.

    Runs inside the caller's session (no commit). Example:
        >>> reopen_installment(session, 12)
        True

    Raises:
        RecordNotFoundError: no installment has that id.
    """
    if InstallmentRepository(session).get(installment_id) is None:
        raise RecordNotFoundError("installment", installment_id)
    return PaymentRepository(session).delete_by_installment(installment_id) > 0


def _count_word(count: int, singular: str) -> str:
    """``1 alterada`` / ``2 alteradas`` (pt-BR plural of the feminine "parcela")."""
    return f"{count} {singular}" if count == 1 else f"{count} {singular}s"


def bulk_summary_text(changed: int, skipped: int) -> str:
    """The pt-BR counts of a batch, e.g. ``bulk_summary_text(2, 1)`` -> "2 alteradas, 1 ignorada"."""
    return f"{_count_word(changed, 'alterada')}, {_count_word(skipped, 'ignorada')}"


class InstallmentPaymentViewModel:
    """Use cases for marking installments paid and for undoing it.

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

    def mark_paid_many(
        self, installment_ids: Sequence[int], paid_on: date | None = None
    ) -> BulkPaymentResult:
        """Pay every installment in one transaction; the already paid are skipped.

        Example:
            >>> vm.mark_paid_many([12, 13]).message
            '2 alteradas, 0 ignoradas'
        """
        when = paid_on or self._today()
        return self._run_many(installment_ids, lambda s, i: settle_installment(s, i, when))

    def undo_paid_many(self, installment_ids: Sequence[int]) -> BulkPaymentResult:
        """Reopen every installment in one transaction; the open ones are skipped.

        Example:
            >>> vm.undo_paid_many([12]).changed
            1
        """
        return self._run_many(installment_ids, reopen_installment)

    def _run_many(
        self, installment_ids: Sequence[int], change: _StatusChange
    ) -> BulkPaymentResult:
        """Apply ``change`` to every id in one unit of work; any failure writes nothing."""
        try:
            with unit_of_work(self._session_factory) as session:
                changed = sum(1 for i in installment_ids if change(session, i))
        except RecordNotFoundError as exc:
            return BulkPaymentResult(False, message=_NOT_FOUND.format(id=exc.identifier))
        except Exception:
            return BulkPaymentResult(False, message=_FAILURE)
        skipped = len(installment_ids) - changed
        return BulkPaymentResult(True, changed, skipped, bulk_summary_text(changed, skipped))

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
        if not settle_installment(session, installment_id, paid_on):
            return PaymentActionResult(False, _ALREADY_PAID.format(id=installment_id))
        return PaymentActionResult(True)

    @staticmethod
    def _undo(session: Session, installment_id: int) -> PaymentActionResult:
        if not reopen_installment(session, installment_id):
            return PaymentActionResult(False, _NOTHING_TO_UNDO.format(id=installment_id))
        return PaymentActionResult(True)
