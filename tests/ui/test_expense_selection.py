"""Which installments a table row stands for (pure logic, no Qt).

A plain row or a rateio part stands for its own installment; a rateio summary
stands for every part under it, so paying the summary means everybody paid.
"""

from datetime import date

from ui.dto import InstallmentRow
from ui.expense_grouping import group_rows
from ui.expense_selection import row_installment_ids, unique_installment_ids


def _row(installment_id: int | None, group_id: int | None = None) -> InstallmentRow:
    return InstallmentRow(
        name="Conta",
        installment_label="1/1",
        amount_display="R$ 10,00",
        due_date_display="10/01/2037",
        payment_method_label="Pix",
        category_label="Casa",
        status="Pendente",
        expense_id=installment_id or 0,
        installment_id=installment_id,
        amount_cents=1_000,
        due_date=date(2037, 1, 10),
        installment_number=1,
        group_id=group_id,
    )


def test_a_plain_row_stands_for_its_own_installment() -> None:
    assert row_installment_ids(_row(4)) == (4,)


def test_a_row_without_installment_stands_for_nothing() -> None:
    assert row_installment_ids(_row(None)) == ()


def test_a_rateio_summary_stands_for_every_part() -> None:
    [summary] = group_rows([_row(1, group_id=7), _row(2, group_id=7), _row(3, group_id=7)])

    assert row_installment_ids(summary) == (1, 2, 3)


def test_a_rateio_part_stands_only_for_itself() -> None:
    [summary] = group_rows([_row(1, group_id=7), _row(2, group_id=7)])

    assert row_installment_ids(summary.parts[1]) == (2,)


def test_unique_ids_keep_the_first_order_and_drop_repeats() -> None:
    assert unique_installment_ids([(1, 2), (2,), (), (5, 1)]) == [1, 2, 5]
