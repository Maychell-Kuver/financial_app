"""Card management viewmodel (no Qt, no direct SQLAlchemy usage).

Creates, updates, deletes and lists cards. Each card lives in two rows
(``payment_method`` + ``card``) written in a single unit of work.
``_execute`` is the ONLY place that catches exceptions and maps them to
pt-BR results. Requirements 1.3, 1.5, 2.7, 3.x, 4.x, 5.x, 9.5.
"""

import json
import logging
from collections.abc import Callable

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Card
from db.repositories import (
    CardRepository,
    DuplicatePaymentMethodNameError,
    ExpenseRepository,
    PaymentMethodInUseError,
    PaymentMethodRepository,
    RecordNotFoundError,
)
from ui.dto import CardFieldError, CardFormValues, CardOperationResult, CardRow
from ui.unit_of_work import unit_of_work
from ui.viewmodels.card_validation import ValidatedCard, validate_card_form

logger = logging.getLogger(__name__)

LOAD_FAILURE_MESSAGE: str = "Não foi possível carregar os cartões."
_SAVE_FAILURE_MESSAGE: str = "Não foi possível salvar o cartão. Nada foi alterado."
_DELETE_FAILURE_MESSAGE: str = "Não foi possível excluir o cartão. Nada foi alterado."


class CardLoadError(Exception):
    """Raised by list_cards when reading cards fails; message is pt-BR.

    Example:
        >>> str(CardLoadError(LOAD_FAILURE_MESSAGE))
        'Não foi possível carregar os cartões.'
    """


class CardHasExpensesError(Exception):
    """Private: the card still has linked expenses, so it cannot be deleted."""

    def __init__(self, nickname: str, count: int) -> None:
        super().__init__(f"card {nickname!r} has {count} linked expenses")
        self.nickname: str = nickname
        self.count: int = count


def _expenses_phrase(count: int) -> str:
    return "1 gasto vinculado" if count == 1 else f"{count} gastos vinculados"


def _blocked_delete_message(nickname: str, count: int) -> str:
    return (
        f"Não é possível excluir o cartão '{nickname}': "
        f"há {_expenses_phrase(count)}."
    )


def _duplicate_message(typed_nickname: str) -> str:
    return f"Já existe uma forma de pagamento com o apelido '{typed_nickname}'."


def _log_failure(operation: str, exc: Exception) -> None:
    logger.error(
        json.dumps(
            {
                "event": "card_operation_failed",
                "operation": operation,
                "error": type(exc).__name__,
            }
        )
    )


def _to_row(card: Card) -> CardRow:
    assert card.id is not None  # rows read from the database always have an id
    return CardRow(
        id=card.id,
        payment_method_id=card.payment_method_id,
        nickname=card.nickname,
        bank=card.bank,
        closing_day=card.closing_day,
        due_day=card.due_day,
    )


def _to_domain(
    card: ValidatedCard, payment_method_id: int, card_id: int | None
) -> Card:
    return Card(
        payment_method_id=payment_method_id,
        nickname=card.nickname,
        bank=card.bank,
        closing_day=card.closing_day,
        due_day=card.due_day,
        id=card_id,
    )


def _ensure_nickname_free(
    methods: PaymentMethodRepository, nickname: str, own_id: int | None
) -> None:
    """Raise DuplicatePaymentMethodNameError if another method has the name.

    Case-insensitive; ``own_id`` (the card's own payment method) is ignored.
    Example:
        >>> _ensure_nickname_free(methods, "Nubank", None)  # raises if taken
    """
    existing_id = methods.find_id_by_name_casefold(nickname)
    if existing_id is not None and existing_id != own_id:
        raise DuplicatePaymentMethodNameError(nickname)


class CardManagementViewModel:
    """Use cases for the cards screen.

    Example:
        >>> vm = CardManagementViewModel(session_factory)
        >>> vm.create(CardFormValues("Nubank", "Nu", "3", "10")).ok
        True
    """

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def list_cards(self) -> list[CardRow]:
        """All cards ordered by (nickname casefold, id); [] when none.

        Raises:
            CardLoadError: "Não foi possível carregar os cartões."
        Example:
            >>> CardManagementViewModel(sf).list_cards()
            []
        """
        try:
            with unit_of_work(self._session_factory) as session:
                cards = CardRepository(session).list_all_full()
        except Exception as exc:
            _log_failure("list", exc)
            raise CardLoadError(LOAD_FAILURE_MESSAGE) from exc
        rows = [_to_row(card) for card in cards]
        return sorted(rows, key=lambda row: (row.nickname.casefold(), row.id))

    def create(self, form: CardFormValues) -> CardOperationResult:
        """Validate, then insert payment method + card in one transaction.

        Example:
            >>> vm.create(CardFormValues("Nubank", "Nu", "3", "10")).ok
            True
        """
        card, errors = validate_card_form(form)
        if card is None:
            return CardOperationResult(False, field_errors=errors)
        return self._execute(
            lambda session: self._create_in(session, card),
            "create",
            _SAVE_FAILURE_MESSAGE,
            form.nickname,
        )

    def update(self, card_id: int, form: CardFormValues) -> CardOperationResult:
        """Validate, then update the card (and rename its method if needed).

        Example:
            >>> vm.update(1, CardFormValues("Roxo", "Nu", "3", "10")).ok
            True
        """
        card, errors = validate_card_form(form)
        if card is None:
            return CardOperationResult(False, field_errors=errors)
        return self._execute(
            lambda session: self._update_in(session, card_id, card),
            "update",
            _SAVE_FAILURE_MESSAGE,
            form.nickname,
        )

    def delete(self, card_id: int) -> CardOperationResult:
        """Delete card + payment method unless expenses are linked.

        Example:
            >>> vm.delete(1).ok
            True
        """
        return self._execute(
            lambda session: self._delete_in(session, card_id),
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
    ) -> CardOperationResult:
        """Run ``operation`` in a unit of work; the only place that catches.

        ``typed_nickname`` is echoed (unstripped) in duplicate-name errors.
        Example:
            >>> vm._execute(lambda s: None, "delete", "falhou", "").ok
            True
        """
        try:
            with unit_of_work(self._session_factory) as session:
                card_id = operation(session)
        except DuplicatePaymentMethodNameError:
            error = CardFieldError("nickname", _duplicate_message(typed_nickname))
            return CardOperationResult(False, field_errors=(error,))
        except RecordNotFoundError as exc:
            message = f"Cartão não encontrado (id {exc.identifier})."
            return CardOperationResult(False, message=message)
        except CardHasExpensesError as exc:
            message = _blocked_delete_message(exc.nickname, exc.count)
            return CardOperationResult(False, message=message)
        except PaymentMethodInUseError:
            message = "Não é possível excluir o cartão: há gastos vinculados."
            return CardOperationResult(False, message=message)
        except Exception as exc:
            _log_failure(operation_name, exc)
            return CardOperationResult(False, message=failure_message)
        return CardOperationResult(True, card_id=card_id)

    @staticmethod
    def _create_in(session: Session, card: ValidatedCard) -> int:
        methods = PaymentMethodRepository(session)
        _ensure_nickname_free(methods, card.nickname, None)
        method_id = methods.add(card.nickname, "card")
        saved = CardRepository(session).add(_to_domain(card, method_id, None))
        assert saved.id is not None
        return saved.id

    @staticmethod
    def _update_in(session: Session, card_id: int, card: ValidatedCard) -> int:
        cards = CardRepository(session)
        current = cards.get(card_id)
        if current is None:
            raise RecordNotFoundError("card", card_id)
        methods = PaymentMethodRepository(session)
        _ensure_nickname_free(methods, card.nickname, current.payment_method_id)
        # Case-only changes differ as strings, so they do rename the method.
        if card.nickname != current.nickname:
            methods.update_name(current.payment_method_id, card.nickname)
        cards.update(_to_domain(card, current.payment_method_id, card_id))
        return card_id

    @staticmethod
    def _delete_in(session: Session, card_id: int) -> None:
        cards = CardRepository(session)
        current = cards.get(card_id)
        if current is None:
            raise RecordNotFoundError("card", card_id)
        expenses = ExpenseRepository(session)
        count = expenses.count_by_payment_method(current.payment_method_id)
        if count > 0:
            raise CardHasExpensesError(current.nickname, count)
        cards.delete(card_id)
        PaymentMethodRepository(session).delete(current.payment_method_id)
