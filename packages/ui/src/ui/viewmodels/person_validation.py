"""Pure validation of the person form (no Qt, no database models).

Requirements 4.1-4.10. Messages are pt-BR: "recebido '<valor>'; esperado ...".
"""

import re
from collections.abc import Collection
from decimal import Decimal

from core.domain import Person
from core.services.person_pay import calculate_pay
from ui.dto import PersonFieldError, PersonFormValues
from ui.formatting import reais_str_to_centavos

NAME_MAX_LENGTH: int = 100
PAYMENT_INFO_MAX_LENGTH: int = 500
PERCENT_MIN: int = 0
PERCENT_MAX: int = 100

# ASCII only and bounded: int() would accept "٣" or "1_0"; a leading "-" is
# allowed here so negatives report "fora do intervalo" instead of "inválido".
_PERCENT_PATTERN = re.compile(r"-?[0-9]{1,9}")


def _error(field: str, label: str, received: str, expected: str) -> PersonFieldError:
    return PersonFieldError(field, f"{label} inválido: recebido '{received}'; esperado {expected}")


def _check_name(
    values: PersonFormValues,
    existing_names: Collection[tuple[int, str]],
    editing_id: int | None,
) -> PersonFieldError | None:
    """Name must be 1..100 chars and unique (case-insensitive), ignoring itself."""
    name = values.name.strip()
    if not name:
        return _error("name", "Nome", values.name, "texto não vazio de 1 a 100 caracteres")
    if len(name) > NAME_MAX_LENGTH:
        return _error("name", "Nome", name, f"no máximo {NAME_MAX_LENGTH} caracteres")
    folded = name.casefold()
    for person_id, other in existing_names:
        if person_id != editing_id and other.strip().casefold() == folded:
            return _error("name", "Nome", name, "nome ainda não cadastrado (sem diferenciar maiúsculas)")
    return None


def _check_roles(values: PersonFormValues) -> PersonFieldError | None:
    """A person needs a role: Membro (owns), Devedor (owes you) or Credor (you owe)."""
    if values.can_own or values.can_be_debtor or values.can_be_creditor:
        return None
    return PersonFieldError(
        "roles", "Selecione ao menos um papel: Membro, Devedor ou Credor."
    )


def _check_payment_info(values: PersonFormValues) -> PersonFieldError | None:
    """Free text on how to pay the creditor, at most PAYMENT_INFO_MAX_LENGTH chars."""
    size = len(values.payment_info.strip())
    if size <= PAYMENT_INFO_MAX_LENGTH:
        return None
    return _error(
        "payment_info", "Como pagar", f"{size} caracteres",
        f"no máximo {PAYMENT_INFO_MAX_LENGTH} caracteres",
    )


def _check_money(field: str, label: str, raw: str) -> tuple[int | None, PersonFieldError | None]:
    """Parse a non-negative pt-BR reais amount into centavos."""
    try:
        return reais_str_to_centavos(raw), None
    except ValueError:
        expected = "valor em reais não negativo, ex.: 1.234,56"
        return None, _error(field, label, raw, expected)


def _check_percent(raw: str) -> tuple[int | None, PersonFieldError | None]:
    """Parse an integer percent in 0..100."""
    expected = f"inteiro de {PERCENT_MIN} a {PERCENT_MAX}"
    text = raw.strip()
    if not _PERCENT_PATTERN.fullmatch(text):
        return None, _error("offering_percent", "Percentual da oferta", raw, expected)
    value = int(text)
    if not PERCENT_MIN <= value <= PERCENT_MAX:
        return None, _error("offering_percent", "Percentual da oferta", raw, expected)
    return value, None


def _check_net(person: Person) -> list[PersonFieldError]:
    """Deductions may not exceed gross, and the computed net may not be negative."""
    gross, deductions = person.gross_salary, person.salary_deductions
    if deductions > gross:
        expected = f"descontos de no máximo {gross} centavos (o salário bruto)"
        return [_error("salary_deductions", "Descontos", str(deductions), expected)]
    pay = calculate_pay(
        gross, deductions, person.is_tither, person.is_offerer, person.offering_percent
    )
    if pay.net_salary < Decimal(0):
        expected = "salário líquido maior ou igual a zero"
        return [_error("salary_deductions", "Salário líquido", str(pay.net_salary), expected)]
    return []


def _percent_for(values: PersonFormValues) -> tuple[int, list[PersonFieldError]]:
    """Percent is only validated for offerers; others store 0."""
    if not values.is_offerer:
        return 0, []
    percent, error = _check_percent(values.offering_percent_text)
    return (percent or 0), ([error] if error else [])


def validate_person_form(
    values: PersonFormValues,
    existing_names: Collection[tuple[int, str]],
    editing_id: int | None,
) -> tuple[Person | None, list[PersonFieldError]]:
    """Validate the form; return the Person (id=editing_id) or the errors.

    Example:
        >>> person, errors = validate_person_form(values, [(1, "Ana")], None)
        >>> errors
        []
    """
    errors: list[PersonFieldError] = []
    name_error = _check_name(values, existing_names, editing_id)
    errors.extend(
        e for e in (name_error, _check_roles(values), _check_payment_info(values)) if e
    )
    gross, gross_error = _check_money("gross_salary", "Salário bruto", values.gross_salary_text)
    deductions, ded_error = _check_money("salary_deductions", "Descontos", values.salary_deductions_text)
    errors.extend(e for e in (gross_error, ded_error) if e)
    percent, percent_errors = _percent_for(values)
    errors.extend(percent_errors)
    if errors or gross is None or deductions is None:
        return None, errors
    person = Person(
        id=editing_id,
        name=values.name.strip(),
        can_own=values.can_own,
        can_be_debtor=values.can_be_debtor,
        can_be_creditor=values.can_be_creditor,
        payment_info=values.payment_info.strip(),
        gross_salary=gross,
        salary_deductions=deductions,
        is_tither=values.is_tither,
        is_offerer=values.is_offerer,
        offering_percent=percent,
        active=True,
    )
    errors = _check_net(person)
    return (None, errors) if errors else (person, [])
