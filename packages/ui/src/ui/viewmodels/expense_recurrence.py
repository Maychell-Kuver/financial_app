"""Recurring purchases: N independent monthly occurrences of one expense.

A recurring purchase is not an installment plan. Each month becomes its own
1/1 Expense, so every occurrence can be paid, edited or deleted on its own.
"N months" counts the purchase month itself (12 => this month plus 11 more).

Everything here is pure (no Qt, no DB): the viewmodel expands a draft into one
draft per month and persists them through its normal single-expense path.
"""

from dataclasses import replace
from datetime import date

from ui.dto import ExpenseDraft

MIN_RECURRENCE_MONTHS = 2
MAX_RECURRENCE_MONTHS = 60

# Day cap shared with the non-credit installment schedule, so a recurrence that
# starts on the 31st never lands on a day missing from a short month.
_MAX_RECURRENCE_DAY = 28


def is_recurring(draft: ExpenseDraft) -> bool:
    """Tell whether the draft asks for monthly occurrences (months != 0)."""
    return draft.recurrence_months != 0


def add_months(start: date, months: int) -> date:
    """Return ``start`` moved ``months`` forward, with the day capped at 28.

    Example:
        >>> add_months(date(2026, 11, 31), 3)
        datetime.date(2027, 2, 28)
    """
    total_month = (start.month - 1) + months
    year = start.year + total_month // 12
    month = total_month % 12 + 1
    return date(year, month, min(start.day, _MAX_RECURRENCE_DAY))


def _shift_optional(day: date | None, months: int) -> date | None:
    """Shift a date by ``months``, leaving a missing date missing."""
    return None if day is None else add_months(day, months)


def _occurrence(draft: ExpenseDraft, step: int) -> ExpenseDraft:
    """Build the draft of occurrence ``step`` (0 = the purchase month itself)."""
    total_month = (draft.ref_month - 1) + step
    return replace(
        draft,
        ref_month=total_month % 12 + 1,
        ref_year=draft.ref_year + total_month // 12,
        purchase_date=_shift_optional(draft.purchase_date, step),
        user_due_date=_shift_optional(draft.user_due_date, step),
        total_installments=1,
        current_installment=1,
        value_type="total",
        recurrence_months=0,
    )


def expand_recurrence(draft: ExpenseDraft) -> list[ExpenseDraft]:
    """Return one 1/1 draft per month, starting with the purchase month.

    Example:
        >>> [d.ref_month for d in expand_recurrence(draft_of_3_months_from_nov)]
        [11, 12, 1]
    """
    return [_occurrence(draft, step) for step in range(draft.recurrence_months)]


def _months_error(draft: ExpenseDraft) -> str | None:
    """Reject a month count outside the accepted range, naming the value."""
    if MIN_RECURRENCE_MONTHS <= draft.recurrence_months <= MAX_RECURRENCE_MONTHS:
        return None
    return (
        f"Meses de recorrência inválidos: {draft.recurrence_months}."
        f" Informe um valor entre {MIN_RECURRENCE_MONTHS} e {MAX_RECURRENCE_MONTHS}."
    )


def _plan_error(draft: ExpenseDraft) -> str | None:
    """Reject installments or a split combined with a recurring purchase."""
    if draft.total_installments != 1 or draft.current_installment != 1:
        return (
            f"Compra recorrente não aceita parcelas: {draft.total_installments}"
            f" parcelas, parcela atual {draft.current_installment}."
            " Use 1 parcela, pois cada mês é um gasto 1 de 1."
        )
    if draft.split:
        return (
            f"Compra recorrente não aceita divisão entre devedores:"
            f" {draft.split_debtor_ids!r}. Desmarque a divisão ou a recorrência."
        )
    return None


def check_recurrence(draft: ExpenseDraft) -> str | None:
    """Validate a recurring draft; None when valid or not recurring."""
    if not is_recurring(draft):
        return None
    return _months_error(draft) or _plan_error(draft)
