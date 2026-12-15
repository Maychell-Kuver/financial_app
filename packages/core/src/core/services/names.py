"""Comparison key for catalog names typed by the user (no Qt, no database).

The items window filters while typing and reuses a stored name instead of
duplicating it, so "acem", " ACÉM " and "Acém" must compare equal.
"""

import unicodedata


def normalize_name(text: str) -> str:
    """Trim, drop accents and case-fold ``text``; inner spaces are kept.

    Example:
        >>> normalize_name(" Guisado de ACÉM ")
        'guisado de acem'
    """
    decomposed = unicodedata.normalize("NFKD", text.strip())
    bare = "".join(char for char in decomposed if not unicodedata.combining(char))
    return bare.casefold()
