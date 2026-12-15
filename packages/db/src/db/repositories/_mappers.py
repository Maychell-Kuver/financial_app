"""Pure conversions between core.domain dataclasses and db.models ORM objects.

This is the single conversion boundary: dates become ISO strings and back,
and nothing here holds state or touches a Session. Keeping the mapping in one
place avoids spreading isoformat()/fromisoformat() calls across repositories.
"""

from datetime import date

from core.domain import (
    Card,
    Expense,
    Installment,
    Payment,
    Person,
    RechargeTerm,
    VoucherCard,
)

from db import models


def date_to_iso(value: date) -> str:
    """Return the ISO 'YYYY-MM-DD' string for a date.

    Example:
        >>> date_to_iso(date(2026, 10, 10))
        '2026-10-10'
    """
    if not isinstance(value, date):
        raise ValueError(
            f"expected a date object, got {value!r} ({type(value).__name__})"
        )
    return value.isoformat()


def iso_to_date(value: str) -> date:
    """Parse an ISO 'YYYY-MM-DD' string into a date.

    Example:
        >>> iso_to_date('2026-10-10')
        datetime.date(2026, 10, 10)
    """
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"invalid ISO date string {value!r}; expected 'YYYY-MM-DD'"
        ) from exc


# --- Card -----------------------------------------------------------------


def card_to_model(card: Card) -> models.Card:
    return models.Card(
        id=card.id,
        payment_method_id=card.payment_method_id,
        nickname=card.nickname,
        bank=card.bank,
        closing_day=card.closing_day,
        due_day=card.due_day,
    )


def model_to_card(model: models.Card) -> Card:
    return Card(
        id=model.id,
        payment_method_id=model.payment_method_id,
        nickname=model.nickname,
        bank=model.bank,
        closing_day=model.closing_day,
        due_day=model.due_day,
    )


# --- Voucher card and recharge term ---------------------------------------


def voucher_to_model(voucher: VoucherCard) -> models.VoucherCard:
    return models.VoucherCard(
        id=voucher.id,
        payment_method_id=voucher.payment_method_id,
        owner_person_id=voucher.owner_person_id,
        nickname=voucher.nickname,
        consider_in_tithe=voucher.consider_in_tithe,
        consider_in_offering=voucher.consider_in_offering,
    )


def model_to_voucher(model: models.VoucherCard) -> VoucherCard:
    return VoucherCard(
        id=model.id,
        payment_method_id=model.payment_method_id,
        owner_person_id=model.owner_person_id,
        nickname=model.nickname,
        consider_in_tithe=model.consider_in_tithe,
        consider_in_offering=model.consider_in_offering,
    )


def term_to_model(term: RechargeTerm) -> models.RechargeTerm:
    return models.RechargeTerm(
        id=term.id,
        voucher_card_id=term.voucher_card_id,
        valid_from_year=term.valid_from_year,
        valid_from_month=term.valid_from_month,
        amount_centavos=term.amount_centavos,
        recharge_day=term.recharge_day,
    )


def model_to_term(model: models.RechargeTerm) -> RechargeTerm:
    return RechargeTerm(
        id=model.id,
        voucher_card_id=model.voucher_card_id,
        valid_from_year=model.valid_from_year,
        valid_from_month=model.valid_from_month,
        amount_centavos=model.amount_centavos,
        recharge_day=model.recharge_day,
    )


# --- Person ---------------------------------------------------------------


def person_to_model(person: Person) -> models.Person:
    """Build the ORM row; flags and roles become 0/1."""
    return models.Person(
        id=person.id,
        name=person.name,
        can_own=int(person.can_own),
        can_be_debtor=int(person.can_be_debtor),
        can_be_creditor=int(person.can_be_creditor),
        payment_info=person.payment_info,
        gross_salary=person.gross_salary,
        salary_deductions=person.salary_deductions,
        is_tither=int(person.is_tither),
        is_offerer=int(person.is_offerer),
        offering_percent=person.offering_percent,
        active=int(person.active),
    )


def model_to_person(model: models.Person) -> Person:
    """Build the domain Person; 0/1 columns become real bools."""
    return Person(
        id=model.id,
        name=model.name,
        can_own=bool(model.can_own),
        can_be_debtor=bool(model.can_be_debtor),
        can_be_creditor=bool(model.can_be_creditor),
        payment_info=model.payment_info,
        gross_salary=model.gross_salary,
        salary_deductions=model.salary_deductions,
        is_tither=bool(model.is_tither),
        is_offerer=bool(model.is_offerer),
        offering_percent=model.offering_percent,
        active=bool(model.active),
    )


# --- Expense --------------------------------------------------------------


def expense_to_model(expense: Expense) -> models.Expense:
    purchase = (
        date_to_iso(expense.purchase_date)
        if expense.purchase_date is not None
        else None
    )
    return models.Expense(
        id=expense.id,
        group_id=expense.group_id,
        recurrence_id=expense.recurrence_id,
        name=expense.name,
        total_amount=expense.total_amount,
        purchase_date=purchase,
        ref_month=expense.ref_month,
        ref_year=expense.ref_year,
        person_id=expense.person_id,
        debtor_id=expense.debtor_id,
        creditor_id=expense.creditor_id,
        category_id=expense.category_id,
        payment_method_id=expense.payment_method_id,
        modality=expense.modality,
        total_installments=expense.total_installments,
    )


def model_to_expense(model: models.Expense) -> Expense:
    purchase = (
        iso_to_date(model.purchase_date)
        if model.purchase_date is not None
        else None
    )
    return Expense(
        id=model.id,
        group_id=model.group_id,
        recurrence_id=model.recurrence_id,
        name=model.name,
        total_amount=model.total_amount,
        purchase_date=purchase,
        ref_month=model.ref_month,
        ref_year=model.ref_year,
        person_id=model.person_id,
        debtor_id=model.debtor_id,
        creditor_id=model.creditor_id,
        category_id=model.category_id,
        payment_method_id=model.payment_method_id,
        modality=model.modality,
        total_installments=model.total_installments,
    )


# --- Installment ----------------------------------------------------------


def _competence_or_due_month(
    installment: Installment,
) -> tuple[int, int]:
    """Return (month, year) of the competence, filling gaps from due_date.

    Non-credit installments carry no explicit competence, so each missing
    field falls back to the due_date month/year (Req 3.1).

    Example:
        >>> _competence_or_due_month(
        ...     Installment(expense_id=1, number=1, amount=1, due_date=date(2027, 1, 5))
        ... )
        (1, 2027)
    """
    month = installment.reference_month
    year = installment.reference_year
    return (
        month if month is not None else installment.due_date.month,
        year if year is not None else installment.due_date.year,
    )


def installment_to_model(installment: Installment) -> models.Installment:
    month, year = _competence_or_due_month(installment)
    return models.Installment(
        id=installment.id,
        expense_id=installment.expense_id,
        number=installment.number,
        amount=installment.amount,
        due_date=date_to_iso(installment.due_date),
        reference_month=month,
        reference_year=year,
    )


def model_to_installment(model: models.Installment) -> Installment:
    return Installment(
        id=model.id,
        expense_id=model.expense_id,
        number=model.number,
        amount=model.amount,
        due_date=iso_to_date(model.due_date),
        reference_month=model.reference_month,
        reference_year=model.reference_year,
    )


# --- Payment --------------------------------------------------------------


def payment_to_model(payment: Payment) -> models.Payment:
    return models.Payment(
        id=payment.id,
        installment_id=payment.installment_id,
        date=date_to_iso(payment.date),
        amount=payment.amount,
    )


def model_to_payment(model: models.Payment) -> Payment:
    return Payment(
        id=model.id,
        installment_id=model.installment_id,
        date=iso_to_date(model.date),
        amount=model.amount,
    )
