from dataclasses import dataclass, field
from datetime import date
from typing import Literal


@dataclass
class Expense:
    """Central expense entity mapping all columns from the `expense` table.

    All monetary values are in centavos (integer). Validation of field
    invariants (e.g. ref_month in [1..12]) is enforced by the service layer,
    not here.

    Example:
        >>> Expense(
        ...     name="Airbnb Chalé",
        ...     total_amount=50_000,
        ...     ref_month=9,
        ...     ref_year=2026,
        ...     person_id=1,
        ...     category_id=2,
        ...     payment_method_id=3,
        ...     total_installments=1,
        ... )
    """

    # Required fields — no defaults
    name: str                  # non-empty
    total_amount: int          # >= 1, centavos
    ref_month: int             # 1–12
    ref_year: int              # >= 2000
    person_id: int
    category_id: int
    payment_method_id: int
    total_installments: int    # >= 1

    # Optional fields — default to None
    id: int | None = field(default=None)
    group_id: int | None = field(default=None)
    # Links the monthly occurrences of one recurring purchase (None otherwise);
    # lets "delete this and the following" find its series.
    recurrence_id: int | None = field(default=None)
    purchase_date: date | None = field(default=None)
    debtor_id: int | None = field(default=None)
    # The person the user owes (a ``person_debt`` expense); None otherwise.
    creditor_id: int | None = field(default=None)
    modality: Literal["credit", "debit"] | None = field(default=None)
