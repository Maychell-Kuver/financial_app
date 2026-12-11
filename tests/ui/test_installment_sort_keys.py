"""The listing rows carry real sort keys next to their display texts (RED-first).

Display strings ("R$ 1.000,00", "10/01/2027", "4/12") do not sort correctly, so
``InstallmentRow`` also holds the cents, the date and the installment number.
"""

from datetime import date

from core.domain import Expense, Installment

from ui.dto import InstallmentRow
from ui.viewmodels.expense_list import map_installment_to_row


def _expense() -> Expense:
    return Expense(
        name="Airbnb",
        total_amount=120_000,
        ref_month=6,
        ref_year=2026,
        person_id=1,
        category_id=2,
        payment_method_id=3,
        total_installments=12,
    )


def test_mapped_row_carries_cents_date_and_number() -> None:
    installment = Installment(
        expense_id=1, number=4, amount=123_456, due_date=date(2027, 1, 10)
    )

    row = map_installment_to_row(
        installment, _expense(), "Nubank", "Viagem", 0, date(2026, 10, 5)
    )

    assert row.amount_cents == 123_456
    assert row.due_date == date(2027, 1, 10)
    assert row.installment_number == 4


def test_sort_keys_have_neutral_defaults() -> None:
    row = InstallmentRow(
        name="x",
        installment_label="1/1",
        amount_display="R$ 0,00",
        due_date_display="01/01/2030",
        payment_method_label="Pix",
        category_label="Mercado",
        status="Pendente",
    )

    assert (row.amount_cents, row.due_date, row.installment_number) == (0, None, 0)


def test_sort_keys_do_not_affect_row_equality() -> None:
    base = dict(
        name="x",
        installment_label="1/1",
        amount_display="R$ 0,00",
        due_date_display="01/01/2030",
        payment_method_label="Pix",
        category_label="Mercado",
        status="Pendente",
    )

    with_keys = InstallmentRow(**base, amount_cents=5, installment_number=3)

    assert with_keys == InstallmentRow(**base)
