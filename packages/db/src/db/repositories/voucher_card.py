"""VoucherCardRepository — persistence for the voucher_card table (the Vale)."""

from sqlalchemy.orm import Session

from core.domain import VoucherCard

from db.models import VoucherCard as VoucherCardModel
from db.repositories._mappers import model_to_voucher, voucher_to_model
from db.repositories.errors import RecordNotFoundError


class VoucherCardRepository:
    """CRUD for Vales. Converts between core.domain.VoucherCard and the ORM model.

    The Session is injected; commit is the caller's job. Deleting a voucher
    removes only its own row: recharge terms and the payment method are the
    caller's responsibility (same contract as ``CardRepository``).
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, voucher: VoucherCard) -> VoucherCard:
        """Insert a voucher and return it with its generated id.

        Example:
            >>> VoucherCardRepository(session).add(
            ...     VoucherCard(payment_method_id=4, nickname="Alelo", owner_person_id=2)
            ... ).id
            1
        """
        model = voucher_to_model(voucher)
        self._session.add(model)
        self._session.flush()
        return model_to_voucher(model)

    def get(self, voucher_id: int) -> VoucherCard | None:
        """Return the voucher for an id, or None if it does not exist."""
        model = self._session.get(VoucherCardModel, voucher_id)
        return model_to_voucher(model) if model is not None else None

    def get_by_payment_method(self, payment_method_id: int) -> VoucherCard | None:
        """Return the voucher bound to a payment method (1:1), or None."""
        model = (
            self._session.query(VoucherCardModel)
            .filter(VoucherCardModel.payment_method_id == payment_method_id)
            .one_or_none()
        )
        return model_to_voucher(model) if model is not None else None

    def list_all(self) -> list[VoucherCard]:
        """Return every voucher ordered by id; ``[]`` when there is none."""
        models = self._session.query(VoucherCardModel).order_by(VoucherCardModel.id).all()
        return [model_to_voucher(m) for m in models]

    def update(self, voucher: VoucherCard) -> VoucherCard:
        """Update nickname, owner and the tithe/offering flags.

        ``id`` and ``payment_method_id`` never change.

        Raises:
            RecordNotFoundError: voucher.id is None or does not exist.
        """
        model = self._require_model(voucher.id)
        model.nickname = voucher.nickname
        model.owner_person_id = voucher.owner_person_id
        model.consider_in_tithe = voucher.consider_in_tithe
        model.consider_in_offering = voucher.consider_in_offering
        self._session.flush()
        return model_to_voucher(model)

    def delete(self, voucher_id: int) -> None:
        """Delete only the voucher row.

        Raises:
            RecordNotFoundError: no voucher has this id.
        """
        self._session.delete(self._require_model(voucher_id))
        self._session.flush()

    def _require_model(self, voucher_id: int | None) -> VoucherCardModel:
        """Fetch the ORM row or raise RecordNotFoundError (None id included)."""
        model = (
            self._session.get(VoucherCardModel, voucher_id)
            if voucher_id is not None
            else None
        )
        if model is None:
            raise RecordNotFoundError("voucher card", voucher_id)
        return model
