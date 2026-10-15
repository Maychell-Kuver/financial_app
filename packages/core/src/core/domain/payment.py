from dataclasses import dataclass, field
from datetime import date


@dataclass
class Payment:
    """A payment (partial or full) applied to an installment.

    Example:
        >>> Payment(installment_id=1, date=date(2026, 10, 10), amount=5_000)
        Payment(installment_id=1, date=datetime.date(2026, 10, 10), amount=5000, id=None)
    """

    installment_id: int
    date: date
    amount: int       # >= 1, centavos
    id: int | None = field(default=None)
