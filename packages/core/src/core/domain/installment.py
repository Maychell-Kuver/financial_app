from dataclasses import dataclass, field
from datetime import date


@dataclass
class Installment:
    """A single installment of an expense.

    Example:
        >>> Installment(expense_id=1, number=1, amount=10_000, due_date=date(2026, 10, 10))
        Installment(expense_id=1, number=1, amount=10000, due_date=datetime.date(2026, 10, 10), id=None)
    """

    expense_id: int
    number: int       # >= 1
    amount: int       # >= 1, centavos
    due_date: date
    id: int | None = field(default=None)
