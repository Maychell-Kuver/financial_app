"""Identity of a recurring purchase (the link between its monthly expenses)."""

import uuid


def new_recurrence_id() -> int:
    """Return a positive 31-bit integer shared by every month of one recurrence.

    The lower 31 bits of a UUID4 always fit a SQLite INTEGER and a Python int
    without sign trouble; zero is skipped so the id is always truthy.

    Example:
        >>> 0 < new_recurrence_id() <= 0x7FFF_FFFF
        True
    """
    while True:
        value = uuid.uuid4().int & 0x7FFF_FFFF
        if value:
            return value
