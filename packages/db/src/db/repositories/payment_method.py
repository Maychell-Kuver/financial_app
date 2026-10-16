"""PaymentMethodRepository — persistence for the payment_method table.

type must be one of 'cash' | 'pix' | 'boleto' | 'card' (enforced by the schema
CHECK constraint, not re-validated here).
"""

from sqlalchemy.orm import Session

from db.models import PaymentMethod


class PaymentMethodRepository:
    """CRUD for payment methods. Returns the generated id on insert."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, name: str, type: str) -> int:
        """Insert a payment method and return its generated id.

        Example:
            >>> PaymentMethodRepository(session).add(name="Nubank", type="card")
            1
        """
        method = PaymentMethod(name=name, type=type)
        self._session.add(method)
        self._session.flush()
        return method.id

    def list_all(self) -> list[tuple[int, str, str]]:
        """Return every payment method as (id, name, type) for dropdowns.

        type is one of 'cash' | 'pix' | 'boleto' | 'card'. Empty table yields
        `[]`, never None.

        Example:
            >>> PaymentMethodRepository(session).list_all()
            [(1, 'Nubank', 'card')]
        """
        return [
            (m.id, m.name, m.type)
            for m in self._session.query(PaymentMethod).all()
        ]
