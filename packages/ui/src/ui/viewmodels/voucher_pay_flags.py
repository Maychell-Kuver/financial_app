"""Rule for the Vale "consider in tithe / offering" choice (no Qt, no database)."""


def effective_pay_flags(
    owner_is_tither: bool,
    owner_is_offerer: bool,
    want_tithe: bool,
    want_offering: bool,
) -> tuple[bool, bool]:
    """Keep each requested flag only when the owner holds the matching role.

    The form hides a checkbox when the owner is not a tither / offerer, so a
    hidden "yes" must never reach the database.

    Example:
        >>> effective_pay_flags(True, False, True, True)
        (True, False)
    """
    return (want_tithe and owner_is_tither, want_offering and owner_is_offerer)
