"""DueDateService — calculates installment due dates for credit card payments.

This module is intentionally side-effect-free: all functions are pure and
operate only on plain Python values. I/O, ORM, and framework imports are
explicitly excluded (see Req 2.5 isolation check).
"""

import calendar
from dataclasses import dataclass
from datetime import date

from core.domain import Card


@dataclass(frozen=True)
class CreditInstallmentSchedule:
    """Due date and competence month of one credit card installment.

    Example:
        >>> CreditInstallmentSchedule(date(2026, 12, 11), 11, 2026).reference_month
        11
    """

    due_date: date
    reference_month: int
    reference_year: int


def _last_day_of_month(year: int, month: int) -> int:
    """Return the last calendar day of the given month.

    Uses calendar.monthrange to handle leap years and varying month lengths.

    Example:
        >>> _last_day_of_month(2024, 2)  # leap year
        29
        >>> _last_day_of_month(2026, 11)
        30
    """
    return calendar.monthrange(year, month)[1]


def _clamp_day(day: int, year: int, month: int) -> int:
    """Return min(day, last_day_of_month(year, month)).

    Prevents constructing an invalid date when the desired due_day exceeds
    the number of days in the target month (e.g. due_day=31 in February).

    Example:
        >>> _clamp_day(31, 2026, 2)
        28
        >>> _clamp_day(10, 2026, 10)
        10
    """
    return min(day, _last_day_of_month(year, month))


def _advance_month(year: int, month: int, months: int) -> tuple[int, int]:
    """Return (new_year, new_month) after advancing `months` months forward.

    Operates only on (year, month) — never touches the day — to avoid
    re-clamping ambiguity. The caller clamps the day when constructing the
    final date object.

    Formula:
        total_month = (month - 1) + months
        new_year    = year + total_month // 12
        new_month   = total_month % 12 + 1

    Example:
        >>> _advance_month(2026, 11, 2)  # Nov + 2 → Jan 2027
        (2027, 1)
        >>> _advance_month(2026, 9, 1)   # Sep + 1 → Oct 2026
        (2026, 10)
    """
    total_month = (month - 1) + months
    new_year = year + total_month // 12
    new_month = total_month % 12 + 1
    return new_year, new_month


def _validate_due_date_args(
    ref_month: int,
    total_installments: int,
    due_day: int,
) -> None:
    """Raise ValueError if any argument is outside its accepted range.

    Each error message includes the argument name, the offending value, and
    the accepted range so callers can identify the problem immediately.

    Example:
        >>> _validate_due_date_args(13, 1, 10)
        ValueError: ref_month=13 is outside accepted range [1, 12]
    """
    if not 1 <= ref_month <= 12:
        raise ValueError(
            f"ref_month={ref_month} is outside accepted range [1, 12]"
        )
    if total_installments < 1:
        raise ValueError(
            f"total_installments={total_installments} is outside accepted range [1, ∞)"
        )
    if not 1 <= due_day <= 31:
        raise ValueError(
            f"due_day={due_day} is outside accepted range [1, 31]"
        )


def calculate_due_dates(
    ref_month: int,
    ref_year: int,
    total_installments: int,
    card: Card,
) -> list[date]:
    """Return a list of due dates of length `total_installments` for a credit card expense.

    The first due date falls in the month *following* ref_month; each subsequent
    installment advances by one more month from that base. The day is clamped to
    card.due_day (or the last day of that month, whichever is smaller).

    Validation is delegated to _validate_due_date_args; a ValueError is raised
    before any date arithmetic if arguments are invalid.

    Example:
        >>> card = Card(payment_method_id=1, nickname="Nu", bank="Nubank",
        ...             closing_day=3, due_day=10)
        >>> calculate_due_dates(9, 2026, 1, card)
        [datetime.date(2026, 10, 10)]
        >>> calculate_due_dates(9, 2026, 12, card)  # parcela 12 → Sep 2027
        [..., datetime.date(2027, 9, 10)]
    """
    _validate_due_date_args(ref_month, total_installments, card.due_day)

    due_dates: list[date] = []
    for installment_number in range(1, total_installments + 1):
        # Installment 1 → ref_month + 1; installment N → ref_month + N
        new_year, new_month = _advance_month(ref_year, ref_month, installment_number)
        clamped_day = _clamp_day(card.due_day, new_year, new_month)
        due_dates.append(date(new_year, new_month, clamped_day))

    return due_dates


def _validate_credit_schedule_args(
    ref_month: int,
    total_installments: int,
    closing_day: int,
    due_day: int,
) -> None:
    """Raise ValueError naming the offending value and its accepted range.

    Example:
        >>> _validate_credit_schedule_args(11, 1, 0, 10)
        ValueError: closing_day=0 is outside accepted range [1, 31]
    """
    if not 1 <= ref_month <= 12:
        raise ValueError(f"ref_month={ref_month} is outside accepted range [1, 12]")
    if total_installments < 1:
        raise ValueError(
            f"total_installments={total_installments} is outside accepted range [1, ∞)"
        )
    if not 1 <= closing_day <= 31:
        raise ValueError(f"closing_day={closing_day} is outside accepted range [1, 31]")
    if not 1 <= due_day <= 31:
        raise ValueError(f"due_day={due_day} is outside accepted range [1, 31]")


def _competence_month(
    purchase_date: date | None,
    ref_month: int,
    ref_year: int,
    closing_day: int,
    due_day: int,
) -> tuple[int, int]:
    """Return (year, month) of the competence of installment 1 (Req 2.9, 2.10).

    The competence is the month of the salary that pays the invoice: the due
    month of installment 1 minus one. This holds for every card, including
    those where due_day <= closing_day (closes 25, due 5). Without a purchase
    date the competence is exactly the reference month; it is not derived from
    a synthetic purchase day because day closing_day+1 does not exist when
    closing_day is 31.

    Example:
        >>> _competence_month(date(2026, 11, 10), 11, 2026, 3, 11)
        (2026, 11)
        >>> _competence_month(date(2026, 12, 4), 12, 2026, 25, 5)
        (2026, 12)
        >>> _competence_month(None, 11, 2026, 31, 5)
        (2026, 11)
    """
    if purchase_date is None:
        return ref_year, ref_month
    closing = _closing_month(purchase_date, closing_day)
    due_y, due_m = _due_base_month(closing, closing_day, due_day)
    return _advance_month(due_y, due_m, -1)


def _closing_month(purchase_date: date, closing_day: int) -> tuple[int, int]:
    """Return (year, month) of the invoice that receives the purchase.

    A purchase up to closing_day closes in its own month, later ones in the
    following month.

    Example:
        >>> _closing_month(date(2026, 12, 4), 25)
        (2026, 12)
        >>> _closing_month(date(2026, 11, 26), 25)
        (2026, 12)
    """
    offset = 0 if purchase_date.day <= closing_day else 1
    return _advance_month(purchase_date.year, purchase_date.month, offset)


def _due_base_month(
    closing: tuple[int, int], closing_day: int, due_day: int
) -> tuple[int, int]:
    """Return (year, month) of installment 1's due date.

    The due day falls in the closing month when it comes after the closing
    day, otherwise in the following month.

    Example:
        >>> _due_base_month((2026, 11), 3, 11)
        (2026, 11)
        >>> _due_base_month((2026, 11), 25, 5)
        (2026, 12)
    """
    months = 0 if due_day > closing_day else 1
    return _advance_month(closing[0], closing[1], months)


def calculate_credit_schedule(
    purchase_date: date | None,
    ref_month: int,
    ref_year: int,
    total_installments: int,
    closing_day: int,
    due_day: int,
    start_installment: int = 1,
) -> list[CreditInstallmentSchedule]:
    """Return due date and competence month for each credit card installment.

    The invoice closes in the purchase month when day <= closing_day, else in
    the next one; it is due in that month when due_day > closing_day, else in
    the following month. Installment 1's competence is that due month minus
    one (the month of the salary that pays it), or ref_month/ref_year without
    a purchase date. Installment N adds N-1 months to both (day clamped to the
    month length).

    ``start_installment`` is the installment the purchase data refers to (the
    one the user is currently at): that installment takes the competence
    described above and the earlier ones step back one month each.

    Example:
        >>> s = calculate_credit_schedule(date(2026, 11, 10), 11, 2026, 1, 3, 11)
        >>> (s[0].due_date, s[0].reference_month, s[0].reference_year)
        (datetime.date(2026, 12, 11), 11, 2026)
    """
    _validate_credit_schedule_args(ref_month, total_installments, closing_day, due_day)
    if start_installment < 1:
        raise ValueError(
            f"start_installment={start_installment} is outside accepted range [1, ∞)"
        )
    competence = _competence_month(
        purchase_date, ref_month, ref_year, closing_day, due_day
    )
    if purchase_date is None:
        # Fallback: the invoice closes the month after the reference competence.
        closing = _advance_month(competence[0], competence[1], 1)
    else:
        closing = _closing_month(purchase_date, closing_day)
    base = _due_base_month(closing, closing_day, due_day)
    # Re-anchor so the reference competence belongs to `start_installment`.
    shift = 1 - start_installment
    competence = _advance_month(competence[0], competence[1], shift)
    base = _advance_month(base[0], base[1], shift)
    schedule: list[CreditInstallmentSchedule] = []
    for step in range(total_installments):
        due_y, due_m = _advance_month(base[0], base[1], step)
        comp_y, comp_m = _advance_month(competence[0], competence[1], step)
        due = date(due_y, due_m, _clamp_day(due_day, due_y, due_m))
        schedule.append(CreditInstallmentSchedule(due, comp_m, comp_y))
    return schedule


def due_date_for_boleto(user_provided_date: date) -> date:
    """Return the due date for a boleto payment, which is always user-supplied.

    Boleto payments have no automatic date logic — the date printed on the slip
    is exactly what the user entered, so this function validates and passes it
    through unchanged.

    Example:
        >>> due_date_for_boleto(date(2026, 10, 15))
        datetime.date(2026, 10, 15)
        >>> due_date_for_boleto(None)
        ValueError: user_provided_date=None is invalid; expected a date object
    """
    if user_provided_date is None or not isinstance(user_provided_date, date):
        raise ValueError(
            f"user_provided_date={user_provided_date!r} is invalid; expected a date object"
        )
    return user_provided_date


def due_date_for_cash_or_pix_or_debit(
    purchase_date: date | None,
    user_provided_date: date | None,
) -> date:
    """Return the effective due date for cash, PIX, or debit payments.

    For these instant payment methods the money leaves the account on the day
    of purchase, so `purchase_date` takes priority. When the purchase date is
    unavailable (e.g. the expense was entered manually without a transaction
    date), `user_provided_date` is used as a fallback.

    At least one argument must be provided; raises ValueError if both are None.

    Example:
        >>> due_date_for_cash_or_pix_or_debit(date(2026, 10, 1), date(2026, 10, 5))
        datetime.date(2026, 10, 1)
        >>> due_date_for_cash_or_pix_or_debit(None, date(2026, 10, 5))
        datetime.date(2026, 10, 5)
        >>> due_date_for_cash_or_pix_or_debit(None, None)
        ValueError: both purchase_date and user_provided_date are None; at least one must be provided
    """
    if purchase_date is not None:
        return purchase_date
    if user_provided_date is not None:
        return user_provided_date
    raise ValueError(
        "both purchase_date and user_provided_date are None; at least one must be provided"
    )
