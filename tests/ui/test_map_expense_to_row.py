"""Pure tests for ui.viewmodels.expense_list.map_expense_to_row.

The mapping Expense → ExpenseRow is a pure function (no Qt, no DB): the caller
resolves the payment-method and category labels and passes them in, and the
function formats the amount in pt-BR reais, carries the installment count and
marks the row as a debtor part when ``debtor_id`` is set.

Covers Requirement 8.2 (Row DTO fields), Requirement 8.4 (pt-BR reais) and
Requirement 8.5 (the mapping, including the formatting, is a pure function).
"""

from core.domain import Expense

from ui.dto import ExpenseRow
from ui.viewmodels.expense_list import map_expense_to_row


def _expense(total_amount: int, *, debtor_id: int | None = None) -> Expense:
    """Build a minimal core Expense for mapping tests (no DB involved)."""
    return Expense(
        name="Compra Mercado",
        total_amount=total_amount,
        ref_month=9,
        ref_year=2026,
        person_id=1,
        category_id=2,
        payment_method_id=3,
        total_installments=12,
        debtor_id=debtor_id,
    )


def test_map_builds_row_with_resolved_labels_and_ptbr_amount() -> None:
    """The row carries resolved labels and the amount as pt-BR reais."""
    expense = _expense(123_456)

    row = map_expense_to_row(expense, "Nubank", "Mercado")

    assert row == ExpenseRow(
        name="Compra Mercado",
        amount_display="R$ 1.234,56",
        payment_method_label="Nubank",
        category_label="Mercado",
        installments=12,
        is_debtor_part=False,
    )


def test_map_uses_total_installments_for_installments_field() -> None:
    """The installments field mirrors expense.total_installments."""
    expense = _expense(10_000)

    row = map_expense_to_row(expense, "Pix", "Lazer")

    assert row.installments == expense.total_installments


def test_map_marks_debtor_part_when_debtor_id_is_set() -> None:
    """A debtor part (debtor_id not None) sets is_debtor_part True."""
    expense = _expense(5_000, debtor_id=7)

    row = map_expense_to_row(expense, "Pix", "Empréstimo")

    assert row.is_debtor_part is True


def test_map_is_not_debtor_part_when_debtor_id_is_none() -> None:
    """An owner part (debtor_id None) sets is_debtor_part False."""
    expense = _expense(5_000, debtor_id=None)

    row = map_expense_to_row(expense, "Pix", "Mercado")

    assert row.is_debtor_part is False
