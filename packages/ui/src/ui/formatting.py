"""Boundary conversions between internal and display representations.

Internally the app stores money as integer centavos and dates as `datetime.date`
(ISO). The UI shows reais in pt-BR ("R$ 1.234,56") and dates as DD/MM/YYYY.
This module is the single place those conversions happen. It is pure: no Qt,
no database, no global state.

Parsing functions raise ``ValueError`` naming the offending value and the
expected format, so a view can surface a precise message to the user.

Example:
    >>> centavos_to_reais_str(123456)
    'R$ 1.234,56'
    >>> reais_str_to_centavos("1.234,56")
    123456
"""

from datetime import date
from decimal import Decimal, localcontext

_REAIS_FORMAT_HINT = "1.234,56"
_DATE_FORMAT_HINT = "DD/MM/YYYY"


def centavos_to_reais_str(centavos: int) -> str:
    """Render integer centavos as a pt-BR currency string.

    Grouping uses dots and the decimal separator is a comma, e.g. 123456 →
    "R$ 1.234,56". A negative amount keeps its sign before the digits.
    """
    negative = centavos < 0
    reais, cents = divmod(abs(centavos), 100)
    grouped = f"{reais:,}".replace(",", ".")
    sign = "-" if negative else ""
    return f"R$ {sign}{grouped},{cents:02d}"


def exact_centavos_to_reais_str(centavos: Decimal) -> str:
    """Render Decimal centavos as pt-BR reais without rounding (2 to 8 places).

    Keeps every significant fractional digit but never fewer than two, e.g.
    ``Decimal("12345.6")`` → "R$ 123,456" and ``Decimal("10000")`` →
    "R$ 100,00". Raises ``ValueError`` naming the value when it is not a
    finite ``Decimal``.
    """
    if not isinstance(centavos, Decimal) or not centavos.is_finite():
        raise ValueError(
            f"Valor em centavos inválido: {centavos}. "
            "Esperado: Decimal finito."
        )
    # Local precision wide enough that scaleb never rounds the digits.
    with localcontext() as ctx:
        ctx.prec = len(centavos.as_tuple().digits) + 8
        plain = format(abs(centavos).scaleb(-2), "f")
    whole, _, fraction = plain.partition(".")
    fraction = fraction.rstrip("0").ljust(2, "0")
    grouped = f"{int(whole):,}".replace(",", ".")
    sign = "-" if centavos < 0 else ""
    return f"R$ {sign}{grouped},{fraction}"


def reais_str_to_centavos(text: str) -> int:
    """Parse a pt-BR reais string into integer centavos.

    Accepts optional "R$" prefix, dot grouping and a comma decimal separator
    with at most two decimal digits ("1.234,56", "1234,56", "10", "1,5").
    Raises ``ValueError`` with the offending value and expected format when the
    text is empty, non-numeric, or carries more than two decimal places.
    """
    cleaned = text.strip().removeprefix("R$").strip().replace(".", "")
    reais_part, separator, cents_part = cleaned.partition(",")

    if not _is_valid_centavos_parts(reais_part, separator, cents_part):
        raise ValueError(
            f"Valor monetário inválido: {text!r}. "
            f"Formato esperado: {_REAIS_FORMAT_HINT!r}."
        )

    cents = cents_part.ljust(2, "0") if separator else "00"
    return int(reais_part) * 100 + int(cents)


def _is_valid_centavos_parts(reais_part: str, separator: str, cents_part: str) -> bool:
    """Return True when the split reais/cents parts form a valid amount."""
    if not reais_part.isdigit():
        return False
    if separator and (not cents_part.isdigit() or len(cents_part) > 2):
        return False
    return True


def date_to_br(value: date) -> str:
    """Render a date as a zero-padded DD/MM/YYYY string."""
    return f"{value.day:02d}/{value.month:02d}/{value.year:04d}"


def br_to_date(text: str) -> date:
    """Parse a DD/MM/YYYY string into a ``date``.

    Raises ``ValueError`` with the offending value and expected format when the
    text is malformed, the year does not have exactly four digits, or it names
    a day/month that is not a real calendar date.

    Example:
        >>> br_to_date("15/12/2026")
        datetime.date(2026, 12, 15)
    """
    parts = text.strip().split("/")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        raise _invalid_date(text)
    # "15/12/206" used to be saved as the year 206, out of the year selector.
    if len(parts[2]) != 4:
        raise _invalid_date(text)

    day, month, year = (int(part) for part in parts)
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise _invalid_date(text) from exc


def _invalid_date(text: str) -> ValueError:
    """Build the standard invalid-date error naming the value and format."""
    return ValueError(
        f"Data inválida: {text!r}. Formato esperado: {_DATE_FORMAT_HINT!r}."
    )
