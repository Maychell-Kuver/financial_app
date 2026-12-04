"""Vale (voucher card) management viewmodel (no Qt, no direct SQLAlchemy usage).

Creates, updates, deletes and lists Vales. A Vale lives in three places
(``payment_method`` type 'voucher', ``voucher_card`` and its recharge terms) that
are always written in a single unit of work. ``_execute`` is the ONLY place that
catches exceptions and maps them to pt-BR results. The clock is injected so the
"term in force" is deterministic in tests.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from core.domain import PersonType, RechargeTerm, VoucherCard
from core.services.recharge_terms import current_term
from db.repositories import (
    DuplicatePaymentMethodNameError,
    ExpenseRepository,
    PaymentMethodRepository,
    PersonRepository,
    RechargeTermRepository,
    RecordNotFoundError,
    VoucherCardRepository,
)
from ui.dto import (
    PersonRef,
    RechargeEditMode,
    VoucherFieldError,
    VoucherFormValues,
    VoucherOperationResult,
    VoucherRow,
)
from ui.unit_of_work import unit_of_work
from ui.viewmodels.payment_method_support import (
    duplicate_message,
    ensure_nickname_free,
    expenses_phrase,
)
from ui.viewmodels.references import ReferenceDataViewModel
from ui.viewmodels.voucher_pay_flags import effective_pay_flags
from ui.viewmodels.voucher_validation import ValidatedVoucher, validate_voucher_form

logger = logging.getLogger(__name__)

LOAD_FAILURE_MESSAGE: str = "Não foi possível carregar os vales."
_SAVE_FAILURE_MESSAGE: str = "Não foi possível salvar o vale. Nada foi alterado."
_DELETE_FAILURE_MESSAGE: str = "Não foi possível excluir o vale. Nada foi alterado."


class VoucherLoadError(Exception):
    """Raised by list_vouchers/list_owners when reading fails; message is pt-BR.

    Example:
        >>> str(VoucherLoadError(LOAD_FAILURE_MESSAGE))
        'Não foi possível carregar os vales.'
    """


class _VoucherHasExpensesError(Exception):
    """Private: the Vale still has linked expenses, so it cannot be deleted."""

    def __init__(self, nickname: str, count: int) -> None:
        super().__init__(f"voucher {nickname!r} has {count} linked expenses")
        self.nickname: str = nickname
        self.count: int = count


class _InvalidOwnerError(Exception):
    """Private: the chosen owner is not an active member."""

    def __init__(self, owner_id: int) -> None:
        super().__init__(f"owner {owner_id!r} is not an active member")
        self.owner_id: int = owner_id


class _NoTermInForceError(Exception):
    """Private: correct_current found no recharge term started yet."""

    def __init__(self, nickname: str) -> None:
        super().__init__(f"voucher {nickname!r} has no recharge term in force")
        self.nickname: str = nickname


def _log_failure(operation: str, exc: Exception) -> None:
    logger.error(
        json.dumps(
            {
                "event": "voucher_operation_failed",
                "operation": operation,
                "error": type(exc).__name__,
            }
        )
    )


def _owner_message(owner_id: int) -> str:
    return f"Dono inválido: recebido '{owner_id}'; esperado uma pessoa membro ativa"


def _no_term_message(nickname: str) -> str:
    return (
        f"O vale '{nickname}' ainda não tem vigência de recarga em curso: "
        "use 'Nova a partir do mês'."
    )


def _blocked_delete_message(nickname: str, count: int) -> str:
    return (
        f"Não é possível excluir o vale '{nickname}': "
        f"há {expenses_phrase(count)}."
    )


def _require_active_member(session: Session, owner_id: int) -> None:
    person = PersonRepository(session).get_person(owner_id)
    if person is None or person.type is not PersonType.MEMBER or not person.active:
        raise _InvalidOwnerError(owner_id)


def _owner_pay_flags(session: Session, data: ValidatedVoucher) -> tuple[bool, bool]:
    """Requested tithe/offering flags narrowed to what the owner's roles allow."""
    owner = PersonRepository(session).get_person(data.owner_id)
    if owner is None:
        return (False, False)
    return effective_pay_flags(
        owner.is_tither,
        owner.is_offerer,
        data.consider_in_tithe,
        data.consider_in_offering,
    )


def _require_voucher(session: Session, voucher_id: int) -> VoucherCard:
    voucher = VoucherCardRepository(session).get(voucher_id)
    if voucher is None:
        raise RecordNotFoundError("voucher card", voucher_id)
    return voucher


def _new_term(voucher_id: int, data: ValidatedVoucher) -> RechargeTerm:
    return RechargeTerm(
        voucher_card_id=voucher_id,
        valid_from_year=data.valid_from_year,
        valid_from_month=data.valid_from_month,
        amount_centavos=data.amount_centavos,
        recharge_day=data.recharge_day,
    )


def _correct_term_in_force(
    session: Session, voucher: VoucherCard, data: ValidatedVoucher, today: date
) -> None:
    """Overwrite amount and day of the term in force this month (typo fix)."""
    terms = RechargeTermRepository(session)
    term = current_term(terms.list_for_voucher(voucher.id), today.year, today.month)
    if term is None:
        raise _NoTermInForceError(voucher.nickname)
    terms.update(
        replace(term, amount_centavos=data.amount_centavos, recharge_day=data.recharge_day)
    )


def _to_row(
    voucher: VoucherCard,
    owner_names: dict[int, str],
    terms: list[RechargeTerm],
    today: date,
) -> VoucherRow:
    assert voucher.id is not None  # rows read from the database always have an id
    term = current_term(terms, today.year, today.month)
    return VoucherRow(
        id=voucher.id,
        payment_method_id=voucher.payment_method_id,
        nickname=voucher.nickname,
        owner_id=voucher.owner_person_id,
        owner_name=owner_names.get(voucher.owner_person_id, ""),
        amount_centavos=term.amount_centavos if term else None,
        recharge_day=term.recharge_day if term else None,
        consider_in_tithe=voucher.consider_in_tithe,
        consider_in_offering=voucher.consider_in_offering,
    )


class VoucherManagementViewModel:
    """Use cases for the Vales screen.

    Example:
        >>> vm = VoucherManagementViewModel(session_factory)
        >>> vm.create(VoucherFormValues("Alelo", 2, "800,00", "5", "12/2026")).ok
        True
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        today: Callable[[], date] = date.today,
    ) -> None:
        self._session_factory = session_factory
        self._today = today

    def default_valid_from(self) -> str:
        """Current month as "MM/AAAA", the form's default start of a new term.

        Example:
            >>> VoucherManagementViewModel(sf, today=lambda: date(2026, 12, 15)).default_valid_from()
            '12/2026'
        """
        today = self._today()
        return f"{today.month:02d}/{today.year}"

    def list_owners(self) -> list[PersonRef]:
        """Active members, ordered by name, who can own a Vale.

        Raises:
            VoucherLoadError: "Não foi possível carregar os vales."
        """
        try:
            with unit_of_work(self._session_factory) as session:
                return ReferenceDataViewModel(session).owners()
        except Exception as exc:
            _log_failure("list_owners", exc)
            raise VoucherLoadError(LOAD_FAILURE_MESSAGE) from exc

    def list_vouchers(self) -> list[VoucherRow]:
        """All Vales ordered by (nickname casefold, id); [] when none.

        Raises:
            VoucherLoadError: "Não foi possível carregar os vales."
        Example:
            >>> VoucherManagementViewModel(sf).list_vouchers()
            []
        """
        try:
            with unit_of_work(self._session_factory) as session:
                rows = self._read_rows(session)
        except Exception as exc:
            _log_failure("list", exc)
            raise VoucherLoadError(LOAD_FAILURE_MESSAGE) from exc
        return sorted(rows, key=lambda row: (row.nickname.casefold(), row.id))

    def _read_rows(self, session: Session) -> list[VoucherRow]:
        people = PersonRepository(session).list_people()
        owner_names = {p.id: p.name for p in people if p.id is not None}
        terms = RechargeTermRepository(session)
        return [
            _to_row(v, owner_names, terms.list_for_voucher(v.id), self._today())
            for v in VoucherCardRepository(session).list_all()
        ]

    def create(self, form: VoucherFormValues) -> VoucherOperationResult:
        """Validate, then insert payment method + Vale + first term atomically.

        Example:
            >>> vm.create(VoucherFormValues("Alelo", 2, "800,00", "5", "12/2026")).ok
            True
        """
        data, errors = validate_voucher_form(form)
        if data is None:
            return VoucherOperationResult(False, field_errors=errors)
        return self._execute(
            lambda session: self._create_in(session, data),
            "create",
            _SAVE_FAILURE_MESSAGE,
            form.nickname,
        )

    def update(
        self, voucher_id: int, form: VoucherFormValues, mode: RechargeEditMode
    ) -> VoucherOperationResult:
        """Validate, then update the Vale and its recharge term per ``mode``.

        ``correct_current`` fixes the term in force today; ``new_from_month``
        adds (or replaces) the term starting at ``form.valid_from``.
        Example:
            >>> vm.update(1, form, "new_from_month").ok
            True
        """
        data, errors = validate_voucher_form(form)
        if data is None:
            return VoucherOperationResult(False, field_errors=errors)
        return self._execute(
            lambda session: self._update_in(session, voucher_id, data, mode),
            "update",
            _SAVE_FAILURE_MESSAGE,
            form.nickname,
        )

    def delete(self, voucher_id: int) -> VoucherOperationResult:
        """Delete terms + Vale + payment method unless expenses are linked.

        Example:
            >>> vm.delete(1).ok
            True
        """
        return self._execute(
            lambda session: self._delete_in(session, voucher_id),
            "delete",
            _DELETE_FAILURE_MESSAGE,
            "",
        )

    def _execute(
        self,
        operation: Callable[[Session], int | None],
        operation_name: str,
        failure_message: str,
        typed_nickname: str,
    ) -> VoucherOperationResult:
        """Run ``operation`` in a unit of work; the only place that catches.

        ``typed_nickname`` is echoed (unstripped) in duplicate-name errors.
        """
        try:
            with unit_of_work(self._session_factory) as session:
                voucher_id = operation(session)
        except (DuplicatePaymentMethodNameError, _InvalidOwnerError) as exc:
            return self._field_failure(exc, typed_nickname)
        except RecordNotFoundError as exc:
            message = f"Vale não encontrado (id {exc.identifier})."
            return VoucherOperationResult(False, message=message)
        except _VoucherHasExpensesError as exc:
            message = _blocked_delete_message(exc.nickname, exc.count)
            return VoucherOperationResult(False, message=message)
        except _NoTermInForceError as exc:
            return VoucherOperationResult(False, message=_no_term_message(exc.nickname))
        except Exception as exc:
            _log_failure(operation_name, exc)
            return VoucherOperationResult(False, message=failure_message)
        return VoucherOperationResult(True, voucher_id=voucher_id)

    @staticmethod
    def _field_failure(exc: Exception, typed_nickname: str) -> VoucherOperationResult:
        if isinstance(exc, _InvalidOwnerError):
            error = VoucherFieldError("owner", _owner_message(exc.owner_id))
        else:
            error = VoucherFieldError("nickname", duplicate_message(typed_nickname))
        return VoucherOperationResult(False, field_errors=(error,))

    @staticmethod
    def _create_in(session: Session, data: ValidatedVoucher) -> int:
        _require_active_member(session, data.owner_id)
        methods = PaymentMethodRepository(session)
        ensure_nickname_free(methods, data.nickname, None)
        method_id = methods.add(data.nickname, "voucher")
        tithe, offering = _owner_pay_flags(session, data)
        saved = VoucherCardRepository(session).add(
            VoucherCard(
                method_id,
                data.nickname,
                data.owner_id,
                consider_in_tithe=tithe,
                consider_in_offering=offering,
            )
        )
        assert saved.id is not None
        RechargeTermRepository(session).upsert(_new_term(saved.id, data))
        return saved.id

    def _update_in(
        self, session: Session, voucher_id: int, data: ValidatedVoucher, mode: RechargeEditMode
    ) -> int:
        current = _require_voucher(session, voucher_id)
        if data.owner_id != current.owner_person_id:
            _require_active_member(session, data.owner_id)
        self._rename(session, current, data.nickname)
        tithe, offering = _owner_pay_flags(session, data)
        VoucherCardRepository(session).update(
            VoucherCard(
                current.payment_method_id,
                data.nickname,
                data.owner_id,
                voucher_id,
                tithe,
                offering,
            )
        )
        if mode == "correct_current":
            _correct_term_in_force(session, current, data, self._today())
        else:
            RechargeTermRepository(session).upsert(_new_term(voucher_id, data))
        return voucher_id

    @staticmethod
    def _rename(session: Session, current: VoucherCard, nickname: str) -> None:
        methods = PaymentMethodRepository(session)
        ensure_nickname_free(methods, nickname, current.payment_method_id)
        # Case-only changes differ as strings, so they do rename the method.
        if nickname != current.nickname:
            methods.update_name(current.payment_method_id, nickname)

    @staticmethod
    def _delete_in(session: Session, voucher_id: int) -> None:
        current = _require_voucher(session, voucher_id)
        count = ExpenseRepository(session).count_by_payment_method(current.payment_method_id)
        if count > 0:
            raise _VoucherHasExpensesError(current.nickname, count)
        RechargeTermRepository(session).delete_for_voucher(voucher_id)
        VoucherCardRepository(session).delete(voucher_id)
        PaymentMethodRepository(session).delete(current.payment_method_id)
