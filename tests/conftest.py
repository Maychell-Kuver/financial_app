from datetime import date

from core.domain import Card, Expense, Installment, Payment


def make_installment(**kwargs) -> Installment:
    """Return an Installment with sensible defaults, overrideable via kwargs.

    Example:
        >>> make_installment(amount=25_000)
        Installment(expense_id=1, number=1, amount=25000, ...)
    """
    defaults: dict = {
        "expense_id": 1,
        "number": 1,
        "amount": 10_000,
        "due_date": date(2026, 10, 10),
    }
    return Installment(**{**defaults, **kwargs})


def make_payment(**kwargs) -> Payment:
    """Return a Payment with sensible defaults, overrideable via kwargs.

    Example:
        >>> make_payment(amount=5_000)
        Payment(installment_id=1, date=date(2026, 10, 10), amount=5000, ...)
    """
    defaults: dict = {
        "installment_id": 1,
        "date": date(2026, 10, 10),
        "amount": 10_000,
    }
    return Payment(**{**defaults, **kwargs})


def make_expense(**kwargs) -> Expense:
    """Return an Expense with sensible defaults, overrideable via kwargs.

    Example:
        >>> make_expense(total_amount=25_000)
        Expense(name='Airbnb Chalé', total_amount=25000, ...)
    """
    defaults: dict = {
        "name": "Airbnb Chalé",
        "total_amount": 50_000,
        "ref_month": 9,
        "ref_year": 2026,
        "person_id": 1,
        "category_id": 2,
        "payment_method_id": 3,
        "total_installments": 1,
    }
    return Expense(**{**defaults, **kwargs})


def make_card(**kwargs) -> Card:
    """Return a Card with sensible defaults, overrideable via kwargs.

    Example:
        >>> make_card(due_day=15)
        Card(payment_method_id=3, nickname='Nubank', ..., due_day=15, ...)
    """
    defaults: dict = {
        "payment_method_id": 3,
        "nickname": "Nubank",
        "bank": "Nubank",
        "closing_day": 3,
        "due_day": 10,
    }
    return Card(**{**defaults, **kwargs})
