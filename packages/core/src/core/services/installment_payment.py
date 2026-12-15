"""Baixa de uma parcela: um pagamento pelo saldo em aberto.

Serviço puro (sem banco). Quem chama informa quanto já foi pago; o pagamento
devolvido cobre o saldo restante, então a parcela passa a contar como paga.
"""

from datetime import date

from core.domain import Installment, Payment


class AlreadyPaidError(ValueError):
    """The installment has no open balance left to pay."""


def pay_in_full(installment: Installment, total_paid: int, paid_on: date) -> Payment:
    """Return the Payment that settles the installment's open balance.

    Example:
        >>> inst = Installment(id=5, expense_id=1, number=3, amount=30_000,
        ...                    due_date=date(2026, 12, 11))
        >>> pay_in_full(inst, 10_000, date(2026, 12, 10)).amount
        20000

    Raises:
        ValueError: the installment has no id (it was never saved).
        AlreadyPaidError: nothing is left to pay.
    """
    if installment.id is None:
        raise ValueError(
            f"installment id is None; expected a saved installment (amount={installment.amount})"
        )
    open_amount = installment.amount - total_paid
    if open_amount <= 0:
        raise AlreadyPaidError(
            f"installment {installment.id} is already paid: amount {installment.amount}"
            f" and paid {total_paid}; expected an open balance"
        )
    return Payment(installment_id=installment.id, date=paid_on, amount=open_amount)
