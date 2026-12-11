"""Alphabetical ordering for every selection list the UI shows.

One place owns the rule (ignore case and accents), so combos, lists and
registration tables all agree: "Água" sits with the A's, "bia" before "Carlos".
"""

import unicodedata
from collections.abc import Callable, Iterable
from typing import TypeVar

T = TypeVar("T")


def alpha_key(text: str) -> str:
    """Sort key that ignores case and accents.

    Example:
        >>> alpha_key("Água") == alpha_key("agua")
        True
    """
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _identity(item: str) -> str:
    return item


def sorted_alphabetically(
    items: Iterable[T], label: Callable[[T], str] = _identity  # type: ignore[assignment]
) -> list[T]:
    """Return ``items`` sorted by ``label(item)``; stable, input untouched.

    Example:
        >>> sorted_alphabetically(["carta", "Beta", "Ágata"])
        ['Ágata', 'Beta', 'carta']
        >>> sorted_alphabetically([(2, "Zeca"), (1, "Ana")], label=lambda p: p[1])
        [(1, 'Ana'), (2, 'Zeca')]
    """
    return sorted(items, key=lambda item: alpha_key(label(item)))
