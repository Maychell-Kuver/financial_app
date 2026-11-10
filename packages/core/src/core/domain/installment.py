from dataclasses import dataclass, field
from datetime import date


@dataclass
class Installment:
    """A single installment of an expense.

    `reference_month`/`reference_year` hold the competence month (the month in
    which the installment is listed). `None` means "derive it from `due_date`"
    when persisting, which keeps non-credit expenses unchanged.

    Example:
        >>> Installment(expense_id=1, number=1, amount=10_000, due_date=date(2026, 10, 10))
        Installment(expense_id=1, number=1, amount=10000, due_date=datetime.date(2026, 10, 10), id=None, reference_month=None, reference_year=None)
    """

    expense_id: int
    number: int       # >= 1
    amount: int       # >= 1, centavos
    due_date: date
    id: int | None = field(default=None)
    reference_month: int | None = field(default=None)
    reference_year: int | None = field(default=None)
