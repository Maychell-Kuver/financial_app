"""Pure validation of the Vale form (no Qt, no database).

Rules: nickname 1..50 chars, owner chosen, recharge amount in reais greater than
zero, recharge day 1..31, "valid from" as MM/AAAA. Every message is pt-BR and
carries the received value and the expected format.
"""

import re
from dataclasses import dataclass

from db.repositories import CARD_DAY_MAX, CARD_DAY_MIN
from ui.dto import VoucherFieldError, VoucherFieldName, VoucherFormValues
from ui.formatting import reais_str_to_centavos
from ui.viewmodels.card_validation import NICKNAME_MAX_LENGTH, parse_day

__all__ = [
    "NICKNAME_MAX_LENGTH",
    "ValidatedVoucher",
    "parse_valid_from",
    "validate_voucher_form",
]

# ASCII digits only, like the day pattern in card_validation.
_VALID_FROM_PATTERN = re.compile(r"([0-9]{1,2})/([0-9]{4})")


@dataclass(frozen=True)
class ValidatedVoucher:
    """Trimmed, parsed Vale values ready to persist.

    Example:
        >>> ValidatedVoucher("Alelo", 2, 80_000, 5, 2026, 12).amount_centavos
        80000
    """

    nickname: str
    owner_id: int
    amount_centavos: int
    recharge_day: int
    valid_from_year: int
    valid_from_month: int
    # What the user asked for; the viewmodel narrows it to the owner's roles.
    consider_in_tithe: bool = False
    consider_in_offering: bool = False


def parse_valid_from(raw: str) -> tuple[int, int] | None:
    """Parse "MM/AAAA" into (year, month); None when malformed or month not 1..12.

    Example:
        >>> parse_valid_from(" 01/2027 ")
        (2027, 1)
    """
    match = _VALID_FROM_PATTERN.fullmatch(raw.strip())
    if match is None:
        return None
    month, year = int(match.group(1)), int(match.group(2))
    return (year, month) if 1 <= month <= 12 else None


def _parse_amount(raw: str) -> int | None:
    """Parse reais text into centavos; None when malformed or not above zero."""
    try:
        centavos = reais_str_to_centavos(raw)
    except ValueError:
        return None
    return centavos if centavos > 0 else None


def _error(
    field: VoucherFieldName, label: str, raw: object, expected: str
) -> VoucherFieldError:
    message = f"{label} inválido: recebido '{raw}'; esperado {expected}"
    return VoucherFieldError(field, message)


def _nickname_error(raw: str) -> VoucherFieldError | None:
    if 1 <= len(raw.strip()) <= NICKNAME_MAX_LENGTH:
        return None
    expected = f"texto não vazio de 1 a {NICKNAME_MAX_LENGTH} caracteres"
    return _error("nickname", "Apelido", raw, expected)


def _owner_error(owner_id: int | None) -> VoucherFieldError | None:
    if owner_id is not None:
        return None
    return _error("owner", "Dono", owner_id, "uma pessoa membro ativa")


def _amount_error(raw: str) -> VoucherFieldError | None:
    if _parse_amount(raw) is not None:
        return None
    expected = "valor em reais maior que zero, formato 800,00"
    return _error("amount", "Valor da recarga", raw, expected)


def _day_error(raw: str) -> VoucherFieldError | None:
    if parse_day(raw) is not None:
        return None
    expected = f"inteiro de {CARD_DAY_MIN} a {CARD_DAY_MAX}"
    return _error("recharge_day", "Dia da recarga", raw, expected)


def _valid_from_error(raw: str) -> VoucherFieldError | None:
    if parse_valid_from(raw) is not None:
        return None
    return _error("valid_from", "Mês de início", raw, "formato MM/AAAA, mês de 1 a 12")


def _collect_errors(form: VoucherFormValues) -> tuple[VoucherFieldError, ...]:
    checks = (
        _nickname_error(form.nickname),
        _owner_error(form.owner_id),
        _amount_error(form.amount),
        _day_error(form.recharge_day),
        _valid_from_error(form.valid_from),
    )
    return tuple(error for error in checks if error is not None)


def validate_voucher_form(
    form: VoucherFormValues,
) -> tuple[ValidatedVoucher | None, tuple[VoucherFieldError, ...]]:
    """Validate all fields; one error per invalid field, in form order.

    Example:
        >>> voucher, errors = validate_voucher_form(
        ...     VoucherFormValues(" Alelo ", 2, "800,00", "5", "12/2026"))
        >>> (voucher.nickname, errors)
        ('Alelo', ())
    """
    errors = _collect_errors(form)
    if errors:
        return None, errors
    amount, day = _parse_amount(form.amount), parse_day(form.recharge_day)
    period = parse_valid_from(form.valid_from)
    assert amount is not None and day is not None and period is not None
    assert form.owner_id is not None  # guaranteed by _collect_errors
    year, month = period
    voucher = ValidatedVoucher(
        form.nickname.strip(), form.owner_id, amount, day, year, month,
        form.consider_in_tithe, form.consider_in_offering,
    )
    return voucher, ()
