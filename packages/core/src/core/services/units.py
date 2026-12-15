"""Units of measure for expense items: conversion to an integer base quantity.

Every quantity is stored as an integer in the family's base unit (grams,
millilitres or units), so 0,5 KG and 500 g are the same stored value and a
future report can add them up. Pure functions: no Qt, no database.

Example:
    >>> to_base_quantity("0,5", "KG")
    500
    >>> format_quantity(500, "KG")
    '0,5'
"""

from decimal import Decimal, InvalidOperation

# unit -> (family, how many base units one of it holds)
_UNITS: dict[str, tuple[str, int]] = {
    "KG": ("mass", 1_000),
    "G": ("mass", 1),
    "L": ("volume", 1_000),
    "ML": ("volume", 1),
    "UN": ("count", 1),
}

_BASE_UNIT: dict[str, str] = {"mass": "G", "volume": "ML", "count": "UN"}

# Units offered per family, the first one being the default.
UNITS_BY_FAMILY: dict[str, tuple[str, ...]] = {
    "mass": ("KG", "G"),
    "volume": ("L", "ML"),
    "count": ("UN",),
}

FAMILIES: tuple[str, ...] = tuple(_BASE_UNIT)


def _normalize(unit: str) -> str:
    """Upper-case the unit and reject one the app does not know, naming it."""
    key = unit.strip().upper()
    if key not in _UNITS:
        raise ValueError(
            f"Unidade inválida: {unit!r}. Use uma de {', '.join(_UNITS)}."
        )
    return key


def unit_family(unit: str) -> str:
    """Return 'mass', 'volume' or 'count' for a unit (case-insensitive).

    Example:
        >>> unit_family("kg")
        'mass'
    """
    return _UNITS[_normalize(unit)][0]


def base_unit(family: str) -> str:
    """Return the base unit of a family ('mass' -> 'G').

    Example:
        >>> base_unit("volume")
        'ML'
    """
    if family not in _BASE_UNIT:
        raise ValueError(
            f"Família de unidade inválida: {family!r}. Use uma de {', '.join(FAMILIES)}."
        )
    return _BASE_UNIT[family]


def _parse_decimal(text: str) -> Decimal | None:
    """Parse a pt-BR number ('0,5', '1.250') or return None when it is not one."""
    cleaned = text.strip().replace(".", "").replace(",", ".")
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def to_base_quantity(text: str, unit: str) -> int:
    """Convert a typed quantity in ``unit`` to the integer base quantity.

    Raises ``ValueError`` (pt-BR, naming the value) when the text is not a
    positive number or does not fit a whole number of base units, so a quantity
    is never silently rounded.

    Example:
        >>> to_base_quantity("5", "KG")
        5000
    """
    factor = _UNITS[_normalize(unit)][1]
    number = _parse_decimal(text)
    if number is None or number <= 0:
        raise ValueError(
            f"Quantidade inválida: {text!r}. Informe um número maior que zero (ex.: 0,5)."
        )
    base = number * factor
    if base != base.to_integral_value():
        raise ValueError(
            f"Quantidade inválida: {text!r} {unit.upper()}."
            " A quantidade deve ser um número inteiro na menor unidade (g, ml ou un)."
        )
    return int(base)


def format_quantity(quantity_base: int, unit: str) -> str:
    """Show a base quantity in ``unit`` with a comma decimal and no trailing zeros.

    Example:
        >>> format_quantity(1250, "KG")
        '1,25'
    """
    factor = _UNITS[_normalize(unit)][1]
    whole, remainder = divmod(quantity_base, factor)
    if remainder == 0:
        return str(whole)
    digits = len(str(factor)) - 1
    fraction = f"{remainder:0{digits}d}".rstrip("0")
    return f"{whole},{fraction}"
