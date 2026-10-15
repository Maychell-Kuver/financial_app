from dataclasses import dataclass, field


@dataclass
class Card:
    """A credit or debit card associated with a payment method.

    closing_day and due_day are calendar day numbers (1–31).

    Example:
        >>> Card(payment_method_id=1, nickname="Nubank", bank="Nubank", closing_day=3, due_day=10)
        Card(payment_method_id=1, nickname='Nubank', bank='Nubank', closing_day=3, due_day=10, id=None)
    """

    payment_method_id: int
    nickname: str     # non-empty
    bank: str         # non-empty
    closing_day: int  # 1–31
    due_day: int      # 1–31
    id: int | None = field(default=None)
