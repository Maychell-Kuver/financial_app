"""PaymentMethodRepository — persistence for the payment_method table.

type must be one of 'cash' | 'pix' | 'boleto' | 'card' | 'voucher' | 'person_debt'
(enforced by the schema CHECK constraint, not re-validated here).
"""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db.models import PaymentMethod
from db.repositories.errors import (
    DuplicatePaymentMethodNameError,
    InvalidRecordValueError,
    PaymentMethodInUseError,
    RecordNotFoundError,
)

PAYMENT_METHOD_NAME_MAX_LENGTH: int = 100
PERSON_DEBT_TYPE: str = "person_debt"
PERSON_DEBT_NAME: str = "Dívida com pessoa"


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

    def ensure_person_debt_method(self) -> int:
        """Return the id of the 'person_debt' method, creating it if absent.

        Idempotent: any existing method of that type is reused whatever its
        name. When "Dívida com pessoa" is already taken by another type, the
        new one is named "Dívida com pessoa (credor)".

        Example:
            >>> PaymentMethodRepository(session).ensure_person_debt_method()
            4
        """
        for method_id, _name, method_type in self.list_all():
            if method_type == PERSON_DEBT_TYPE:
                return method_id
        name = PERSON_DEBT_NAME
        if self.find_id_by_name_casefold(name) is not None:
            name = f"{PERSON_DEBT_NAME} (credor)"
        return self.add(name=name, type=PERSON_DEBT_TYPE)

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

    def update_name(self, payment_method_id: int, name: str) -> None:
        """Rename a payment method, keeping its type.

        Raises InvalidRecordValueError (empty/blank/>100 chars), then
        RecordNotFoundError, then DuplicatePaymentMethodNameError (UNIQUE).

        Example:
            >>> PaymentMethodRepository(session).update_name(1, "Nubank Roxo")
        """
        _validate_name(name)
        method = self._get_or_raise(payment_method_id)
        method.name = name
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicatePaymentMethodNameError(name) from exc

    def delete(self, payment_method_id: int) -> None:
        """Delete a payment method; raises PaymentMethodInUseError if referenced.

        Example:
            >>> PaymentMethodRepository(session).delete(1)
        """
        method = self._get_or_raise(payment_method_id)
        self._session.delete(method)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise PaymentMethodInUseError(payment_method_id) from exc

    def find_id_by_name_casefold(self, name: str) -> int | None:
        """Return the id whose name equals `name` ignoring case/outer spaces.

        Comparison is done in Python because SQLite lower() ignores accents.

        Example:
            >>> PaymentMethodRepository(session).find_id_by_name_casefold(" nubank ")
            1
        """
        target = name.strip().casefold()
        for method_id, method_name, _ in self.list_all():
            if method_name.strip().casefold() == target:
                return method_id
        return None

    def _get_or_raise(self, payment_method_id: int) -> PaymentMethod:
        method = self._session.get(PaymentMethod, payment_method_id)
        if method is None:
            raise RecordNotFoundError("payment method", payment_method_id)
        return method


def _validate_name(name: str) -> None:
    """Reject blank names and names over PAYMENT_METHOD_NAME_MAX_LENGTH."""
    if not name.strip() or len(name) > PAYMENT_METHOD_NAME_MAX_LENGTH:
        raise InvalidRecordValueError(
            "name", name, f"1 to {PAYMENT_METHOD_NAME_MAX_LENGTH} non-blank characters"
        )
