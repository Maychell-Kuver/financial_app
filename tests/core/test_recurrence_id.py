"""``new_recurrence_id`` and the ``Expense.recurrence_id`` domain field."""

from core.domain import Expense
from core.services.recurrence import new_recurrence_id


def test_recurrence_id_is_a_positive_31_bit_integer() -> None:
    for _ in range(200):
        value = new_recurrence_id()

        assert isinstance(value, int)
        assert 0 < value <= 0x7FFF_FFFF


def test_recurrence_ids_are_not_repeated() -> None:
    assert len({new_recurrence_id() for _ in range(500)}) == 500


def test_expense_has_no_recurrence_by_default() -> None:
    expense = Expense(
        name="Gasto", total_amount=100, ref_month=1, ref_year=2026,
        person_id=1, category_id=1, payment_method_id=1, total_installments=1,
    )

    assert expense.recurrence_id is None
