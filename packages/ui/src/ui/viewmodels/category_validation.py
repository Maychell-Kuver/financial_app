"""Category name validation (no Qt, no database access).

Pure function: the caller passes the stored ``(id, name)`` pairs, so it is easy
to test and the viewmodel decides which transaction supplies them.
"""

EMPTY_NAME_MESSAGE: str = "Informe o nome da categoria."


def validate_category_name(
    name: str, existing: list[tuple[int, str]], editing_id: int | None
) -> tuple[str, str | None]:
    """Return ``(trimmed_name, error)``; ``error`` is a pt-BR message or None.

    A name clashes with another category ignoring case and surrounding spaces;
    the category being edited (``editing_id``) never clashes with itself.

    Example:
        >>> validate_category_name(" Pets ", [(1, "Mercado")], None)
        ('Pets', None)
    """
    clean = name.strip()
    if not clean:
        return clean, EMPTY_NAME_MESSAGE
    target = clean.casefold()
    for category_id, stored in existing:
        if category_id != editing_id and stored.strip().casefold() == target:
            return clean, f"Já existe uma categoria chamada '{clean}'."
    return clean, None
