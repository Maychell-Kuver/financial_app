"""RechargeTermRepository — persistence for voucher_recharge_term (Vale recharge history)."""

from sqlalchemy import delete
from sqlalchemy.orm import Session

from core.domain import RechargeTerm

from db.models import RechargeTerm as RechargeTermModel
from db.repositories._mappers import model_to_term, term_to_model
from db.repositories.card import _validate_day
from db.repositories.errors import InvalidRecordValueError, RecordNotFoundError

_MONTH_EXPECTED: str = "integer between 1 and 12"
_AMOUNT_EXPECTED: str = "integer centavos greater than 0"


def _validate_term(term: RechargeTerm) -> None:
    """Raise InvalidRecordValueError unless month, amount and day are in range."""
    month, amount = term.valid_from_month, term.amount_centavos
    if isinstance(month, bool) or not isinstance(month, int) or not 1 <= month <= 12:
        raise InvalidRecordValueError("valid_from_month", month, _MONTH_EXPECTED)
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        raise InvalidRecordValueError("amount_centavos", amount, _AMOUNT_EXPECTED)
    _validate_day("recharge_day", term.recharge_day)


class RechargeTermRepository:
    """CRUD for recharge terms. The Session is injected; commit is the caller's job.

    Example:
        >>> repo = RechargeTermRepository(session)
        >>> repo.upsert(RechargeTerm(1, 2026, 12, 80_000, 5)).amount_centavos
        80000
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert(self, term: RechargeTerm) -> RechargeTerm:
        """Insert the term, or replace amount and day of the same voucher/month.

        Raises:
            InvalidRecordValueError: month, amount or day out of range.
        """
        _validate_term(term)
        existing = self._find_by_period(term)
        if existing is None:
            model = term_to_model(term)
            self._session.add(model)
        else:
            existing.amount_centavos = term.amount_centavos
            existing.recharge_day = term.recharge_day
            model = existing
        self._session.flush()
        return model_to_term(model)

    def update(self, term: RechargeTerm) -> RechargeTerm:
        """Correct amount and day of an existing term, found by id.

        Raises:
            InvalidRecordValueError: month, amount or day out of range.
            RecordNotFoundError: term.id is None or does not exist.
        """
        _validate_term(term)
        model = self._require_model(term.id)
        model.amount_centavos = term.amount_centavos
        model.recharge_day = term.recharge_day
        self._session.flush()
        return model_to_term(model)

    def list_for_voucher(self, voucher_id: int) -> list[RechargeTerm]:
        """Return the voucher's terms ordered by (year, month); ``[]`` when none."""
        models = (
            self._session.query(RechargeTermModel)
            .filter(RechargeTermModel.voucher_card_id == voucher_id)
            .order_by(RechargeTermModel.valid_from_year, RechargeTermModel.valid_from_month)
            .all()
        )
        return [model_to_term(m) for m in models]

    def delete_for_voucher(self, voucher_id: int) -> None:
        """Delete every term of one voucher (no error when it has none)."""
        self._session.execute(
            delete(RechargeTermModel).where(RechargeTermModel.voucher_card_id == voucher_id)
        )
        self._session.flush()

    def _find_by_period(self, term: RechargeTerm) -> RechargeTermModel | None:
        return (
            self._session.query(RechargeTermModel)
            .filter(
                RechargeTermModel.voucher_card_id == term.voucher_card_id,
                RechargeTermModel.valid_from_year == term.valid_from_year,
                RechargeTermModel.valid_from_month == term.valid_from_month,
            )
            .one_or_none()
        )

    def _require_model(self, term_id: int | None) -> RechargeTermModel:
        """Fetch the ORM row or raise RecordNotFoundError (None id included)."""
        model = self._session.get(RechargeTermModel, term_id) if term_id is not None else None
        if model is None:
            raise RecordNotFoundError("recharge term", term_id)
        return model
