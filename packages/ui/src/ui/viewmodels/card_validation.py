"""Pure validation of the card form (no Qt, no database models).

Requirements 2.1-2.6, 2.9, 2.10.
"""

import re

from db.repositories import CARD_DAY_MAX, CARD_DAY_MIN
from ui.dto import CardFieldError, CardFieldName, CardFormValues
from dataclasses import dataclass

NICKNAME_MAX_LENGTH: int = 50
BANK_MAX_LENGTH: int = 50

# ASCII only and bounded length: int() would accept "٣" or "1_0", and huge
# digit strings are rejected before conversion.
_DAY_PATTERN = re.compile(r"[0-9]{1,9}")


@dataclass(frozen=True)
class ValidatedCard:
    """Trimmed, range-checked card values ready to persist.

    Example:
        >>> ValidatedCard("Nubank", "Nu", 3, 10).due_day
        10
    """

    nickname: str
    bank: str
    closing_day: int
    due_day: int


def parse_day(raw: str) -> int | None:
    """Parse a day of month; None when not an ASCII integer in 1..31.

    Example:
        >>> parse_day(" 07 ")
        7
    """
    text = raw.strip()
    if not _DAY_PATTERN.fullmatch(text):
        return None
    value = int(text)
    return value if CARD_DAY_MIN <= value <= CARD_DAY_MAX else None


def validate_text_field(
    label: str, field: CardFieldName, raw: str, max_length: int
) -> CardFieldError | None:
    """Error when the stripped text is not 1..max_length chars.

    Example:
        >>> validate_text_field("Apelido", "nickname", "  ", 50).field
        'nickname'
    """
    if 1 <= len(raw.strip()) <= max_length:
        return None
    message = (
        f"{label} inválido: recebido '{raw}'; "
        f"esperado texto não vazio de 1 a {max_length} caracteres"
    )
    return CardFieldError(field, message)


def _validate_day_field(
    label: str, field: CardFieldName, raw: str
) -> CardFieldError | None:
    if parse_day(raw) is not None:
        return None
    message = (
        f"{label} inválido: recebido '{raw}'; "
        f"esperado inteiro de {CARD_DAY_MIN} a {CARD_DAY_MAX}"
    )
    return CardFieldError(field, message)


def _collect_errors(form: CardFormValues) -> tuple[CardFieldError, ...]:
    checks = (
        validate_text_field("Apelido", "nickname", form.nickname, NICKNAME_MAX_LENGTH),
        validate_text_field("Banco", "bank", form.bank, BANK_MAX_LENGTH),
        _validate_day_field("Dia de fechamento", "closing_day", form.closing_day),
        _validate_day_field("Dia de vencimento", "due_day", form.due_day),
    )
    return tuple(error for error in checks if error is not None)


def validate_card_form(
    form: CardFormValues,
) -> tuple[ValidatedCard | None, tuple[CardFieldError, ...]]:
    """Validate all fields; one error per invalid field, in form order.

    Example:
        >>> card, errors = validate_card_form(CardFormValues(" Nubank ", "Nu", "3", "10"))
        >>> (card.nickname, errors)
        ('Nubank', ())
    """
    errors = _collect_errors(form)
    if errors:
        return None, errors
    closing, due = parse_day(form.closing_day), parse_day(form.due_day)
    assert closing is not None and due is not None  # guaranteed by _collect_errors
    card = ValidatedCard(form.nickname.strip(), form.bank.strip(), closing, due)
    return card, ()
