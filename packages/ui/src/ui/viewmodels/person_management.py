"""Person management viewmodel (no Qt, no direct SQLAlchemy usage).

Lists, creates, updates, deactivates and reactivates people. There is NO
delete operation on purpose: people referenced by expenses are only ever
deactivated. ``_execute`` is the ONLY place that catches exceptions and maps
them to pt-BR results. Requirements 4.x, 6.x, 7.5.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Person
from core.services.person_pay import PersonPay
from core.services.voucher_pay import VoucherPayInput
from db.repositories import (
    PaymentMethodRepository,
    PersonRepository,
    RecordNotFoundError,
)
from ui.dto import (
    PersonFieldError,
    PersonFormValues,
    PersonOperationResult,
    PersonRow,
)
from ui.formatting import centavos_to_reais_str, exact_centavos_to_reais_str
from ui.unit_of_work import unit_of_work
from ui.viewmodels.person_validation import validate_person_form
from ui.viewmodels.voucher_sources import owner_voucher_inputs, pay_with_voucher_income

logger = logging.getLogger(__name__)

NOT_APPLICABLE_TEXT: str = "—"
LOAD_FAILURE_MESSAGE: str = "Não foi possível carregar as pessoas."
_SAVE_FAILURE_MESSAGE: str = "Não foi possível salvar a pessoa. Nada foi alterado."
_STATUS_FAILURE_MESSAGE: str = (
    "Não foi possível alterar o status da pessoa. Nada foi alterado."
)

def _role_label(person: Person) -> str:
    """Roles joined for the people list: "Membro", "Membro e Devedor", "Membro, Devedor e Credor".

    At least one role is always set (ck_person_has_role).
    """
    roles = [
        label
        for label, held in (
            ("Membro", person.can_own),
            ("Devedor", person.can_be_debtor),
            ("Credor", person.can_be_creditor),
        )
        if held
    ]
    if len(roles) <= 1:
        return "".join(roles)
    return f"{', '.join(roles[:-1])} e {roles[-1]}"


class PersonLoadError(Exception):
    """Raised by list_rows/get_form_values when reading fails; message is pt-BR.

    Example:
        >>> str(PersonLoadError(LOAD_FAILURE_MESSAGE))
        'Não foi possível carregar as pessoas.'
    """


class _InvalidPersonFormError(Exception):
    """Private: the form failed validation inside the unit of work."""

    def __init__(self, errors: list[PersonFieldError]) -> None:
        super().__init__(f"invalid person form: {len(errors)} error(s)")
        self.errors: tuple[PersonFieldError, ...] = tuple(errors)


def _log_failure(operation: str, exc: Exception) -> None:
    logger.error(
        json.dumps(
            {
                "event": "person_operation_failed",
                "operation": operation,
                "error": type(exc).__name__,
            }
        )
    )


def _total_text(applies: bool, amount: Decimal) -> str:
    """The total as money, or a dash when the person has no such role."""
    return exact_centavos_to_reais_str(amount) if applies else NOT_APPLICABLE_TEXT


def _to_row(person: Person, pay: PersonPay) -> PersonRow:
    assert person.id is not None  # rows read from the database always have an id
    return PersonRow(
        id=person.id,
        name=person.name,
        type_label=_role_label(person),
        status_label="Ativa" if person.active else "Inativa",
        net_salary_text=exact_centavos_to_reais_str(pay.net_salary),
        active=person.active,
        tithe_total_text=_total_text(person.is_tither, pay.tithe),
        offering_total_text=_total_text(person.is_offerer, pay.offering),
    )


def _to_form_values(person: Person) -> PersonFormValues:
    return PersonFormValues(
        name=person.name,
        can_own=person.can_own,
        can_be_debtor=person.can_be_debtor,
        gross_salary_text=centavos_to_reais_str(person.gross_salary),
        salary_deductions_text=centavos_to_reais_str(person.salary_deductions),
        is_tither=person.is_tither,
        is_offerer=person.is_offerer,
        offering_percent_text=str(person.offering_percent),
        can_be_creditor=person.can_be_creditor,
        payment_info=person.payment_info,
    )


def _ensure_debt_method_for(session: Session, person: Person) -> None:
    """Register the 'Dívida com pessoa' payment method once a creditor exists.

    A debt needs a creditor, so the method is created the first time someone
    gets the creditor role (idempotent). Doing it here keeps the bootstrap and
    the migration free of data changes.
    """
    if person.can_be_creditor:
        PaymentMethodRepository(session).ensure_person_debt_method()


def _validated(
    session: Session, values: PersonFormValues, editing_id: int | None
) -> Person:
    """Validate against the names stored in this transaction; raise if invalid."""
    people = PersonRepository(session).list_people()
    names = [(p.id, p.name) for p in people if p.id is not None]
    person, errors = validate_person_form(values, names, editing_id)
    if person is None:
        raise _InvalidPersonFormError(errors)
    return person


class PersonManagementViewModel:
    """Use cases for the people screen.

    Example:
        >>> vm = PersonManagementViewModel(session_factory)
        >>> vm.deactivate(1).ok
        True
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        today: Callable[[], date] = date.today,
    ) -> None:
        """``today`` picks the month whose Vale recharge counts (injected in tests)."""
        self._session_factory = session_factory
        self._today = today

    def list_rows(self) -> list[PersonRow]:
        """All people (active or not) as display rows, ordered by name.

        The net salary discounts the tithe/offering of the person's Vales and
        adds what the Vales receive, using the recharge in force this month.

        Raises:
            PersonLoadError: "Não foi possível carregar as pessoas."
        Example:
            >>> PersonManagementViewModel(sf).list_rows()
            []
        """
        today = self._today()
        try:
            with unit_of_work(self._session_factory) as session:
                people = PersonRepository(session).list_people()
                pays = [
                    pay_with_voucher_income(session, person, today.year, today.month)
                    for person in people
                ]
            return [_to_row(person, pay) for person, pay in zip(people, pays)]
        except Exception as exc:
            _log_failure("list", exc)
            raise PersonLoadError(LOAD_FAILURE_MESSAGE) from exc

    def list_voucher_sources(self, person_id: int) -> list[VoucherPayInput]:
        """Vales of the person with this month's recharge, for the edit dialog.

        Raises:
            PersonLoadError: "Não foi possível carregar as pessoas."
        Example:
            >>> vm.list_voucher_sources(1)
            [VoucherPayInput(label='Swile', recharge_centavos=10000, ...)]
        """
        today = self._today()
        try:
            with unit_of_work(self._session_factory) as session:
                return owner_voucher_inputs(session, person_id, today.year, today.month)
        except Exception as exc:
            _log_failure("list_voucher_sources", exc)
            raise PersonLoadError(LOAD_FAILURE_MESSAGE) from exc

    def get_form_values(self, person_id: int) -> PersonFormValues:
        """Stored data of one person as form text, to prefill the edit dialog.

        Raises:
            PersonLoadError: unknown id (message names it) or read failure.
        Example:
            >>> vm.get_form_values(1).name
            'Ana'
        """
        try:
            with unit_of_work(self._session_factory) as session:
                person = PersonRepository(session).get_person(person_id)
        except Exception as exc:
            _log_failure("get_form_values", exc)
            raise PersonLoadError(LOAD_FAILURE_MESSAGE) from exc
        if person is None:
            raise PersonLoadError(f"Pessoa não encontrada (id {person_id}).")
        return _to_form_values(person)

    def create(self, values: PersonFormValues) -> PersonOperationResult:
        """Validate, then insert an active person.

        Example:
            >>> vm.create(values).ok
            True
        """
        return self._execute(
            lambda session: self._create_in(session, values),
            "create",
            _SAVE_FAILURE_MESSAGE,
        )

    def update(self, person_id: int, values: PersonFormValues) -> PersonOperationResult:
        """Validate, then overwrite the person keeping its ``active`` flag.

        Example:
            >>> vm.update(1, values).ok
            True
        """
        return self._execute(
            lambda session: self._update_in(session, person_id, values),
            "update",
            _SAVE_FAILURE_MESSAGE,
        )

    def deactivate(self, person_id: int) -> PersonOperationResult:
        """Mark the person inactive; expenses are untouched.

        Example:
            >>> vm.deactivate(1).ok
            True
        """
        return self._execute(
            lambda session: self._set_active_in(session, person_id, False),
            "deactivate",
            _STATUS_FAILURE_MESSAGE,
        )

    def reactivate(self, person_id: int) -> PersonOperationResult:
        """Mark the person active again.

        Example:
            >>> vm.reactivate(1).ok
            True
        """
        return self._execute(
            lambda session: self._set_active_in(session, person_id, True),
            "reactivate",
            _STATUS_FAILURE_MESSAGE,
        )

    def _execute(
        self,
        operation: Callable[[Session], int],
        operation_name: str,
        failure_message: str,
    ) -> PersonOperationResult:
        """Run ``operation`` in a unit of work (rollback on error); only catcher.

        Example:
            >>> vm._execute(lambda s: 1, "create", "falhou").ok
            True
        """
        try:
            with unit_of_work(self._session_factory) as session:
                person_id = operation(session)
        except _InvalidPersonFormError as exc:
            return PersonOperationResult(False, errors=exc.errors)
        except RecordNotFoundError as exc:
            message = f"Pessoa não encontrada (id {exc.identifier})."
            return PersonOperationResult(False, message=message)
        except Exception as exc:
            _log_failure(operation_name, exc)
            return PersonOperationResult(False, message=failure_message)
        return PersonOperationResult(True, person_id=person_id)

    @staticmethod
    def _create_in(session: Session, values: PersonFormValues) -> int:
        person = _validated(session, values, None)
        person_id = PersonRepository(session).add_person(person)
        _ensure_debt_method_for(session, person)
        return person_id

    @staticmethod
    def _update_in(session: Session, person_id: int, values: PersonFormValues) -> int:
        people = PersonRepository(session)
        current = people.get_person(person_id)
        if current is None:
            raise RecordNotFoundError("person", person_id)
        person = _validated(session, values, person_id)
        # The form always yields active=True; editing must not flip the status.
        people.update_person(replace(person, active=current.active))
        _ensure_debt_method_for(session, person)
        return person_id

    @staticmethod
    def _set_active_in(session: Session, person_id: int, active: bool) -> int:
        PersonRepository(session).set_active(person_id, active)
        return person_id
