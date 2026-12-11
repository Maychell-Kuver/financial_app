"""Multi-column ordering of the expenses table (pure logic, RED-first tests).

Rules: a click cycles a column ASC -> DESC -> out; columns keep the order in which
they entered; no criterion means due date ascending; ties keep the original order.
"""

from datetime import date

from ui.dto import InstallmentRow
from ui.expense_sort import (
    COL_AMOUNT,
    COL_CATEGORY,
    COL_DUE_DATE,
    COL_INSTALLMENT,
    COL_NAME,
    COL_STATUS,
    SortCriterion,
    SortDirection,
    cycle_sort,
    sort_rows,
)

ASC = SortDirection.ASC
DESC = SortDirection.DESC


def _row(
    name: str = "Gasto",
    *,
    due: date | None = date(2030, 3, 10),
    cents: int = 1_000,
    number: int = 1,
    status: str = "Pendente",
    category: str = "Mercado",
) -> InstallmentRow:
    return InstallmentRow(
        name=name,
        installment_label=f"{number}/12",
        amount_display="R$ 0,00",
        due_date_display="10/03/2030",
        payment_method_label="Pix",
        category_label=category,
        status=status,
        amount_cents=cents,
        due_date=due,
        installment_number=number,
    )


def _names(rows: list[InstallmentRow]) -> list[str]:
    return [row.name for row in rows]


# --- cycle_sort ---------------------------------------------------------------


def test_cycle_first_click_adds_column_ascending() -> None:
    assert cycle_sort((), COL_AMOUNT) == (SortCriterion(COL_AMOUNT, ASC),)


def test_cycle_second_click_turns_descending() -> None:
    state = cycle_sort((), COL_AMOUNT)

    assert cycle_sort(state, COL_AMOUNT) == (SortCriterion(COL_AMOUNT, DESC),)


def test_cycle_third_click_removes_the_column() -> None:
    state = cycle_sort(cycle_sort((), COL_AMOUNT), COL_AMOUNT)

    assert cycle_sort(state, COL_AMOUNT) == ()


def test_cycle_new_column_goes_to_the_end() -> None:
    state = cycle_sort(cycle_sort((), COL_AMOUNT), COL_NAME)

    assert state == (SortCriterion(COL_AMOUNT, ASC), SortCriterion(COL_NAME, ASC))


def test_cycle_keeps_position_when_advancing_an_existing_column() -> None:
    state = cycle_sort(cycle_sort((), COL_AMOUNT), COL_NAME)

    state = cycle_sort(state, COL_AMOUNT)

    assert state == (SortCriterion(COL_AMOUNT, DESC), SortCriterion(COL_NAME, ASC))


def test_cycle_removing_a_column_keeps_the_others_in_order() -> None:
    state = (
        SortCriterion(COL_AMOUNT, DESC),
        SortCriterion(COL_NAME, ASC),
        SortCriterion(COL_CATEGORY, ASC),
    )

    assert cycle_sort(state, COL_AMOUNT) == (
        SortCriterion(COL_NAME, ASC),
        SortCriterion(COL_CATEGORY, ASC),
    )


# --- sort_rows ----------------------------------------------------------------


def test_no_criterion_sorts_by_due_date_ascending() -> None:
    rows = [
        _row("tarde", due=date(2030, 5, 1)),
        _row("cedo", due=date(2030, 3, 1)),
        _row("meio", due=date(2030, 4, 1)),
    ]

    assert _names(sort_rows(rows, ())) == ["cedo", "meio", "tarde"]


def test_missing_due_date_goes_last_by_default() -> None:
    rows = [_row("sem", due=None), _row("com", due=date(2030, 3, 1))]

    assert _names(sort_rows(rows, ())) == ["com", "sem"]


def test_missing_due_date_goes_last_even_descending() -> None:
    rows = [_row("sem", due=None), _row("com", due=date(2030, 3, 1))]

    result = sort_rows(rows, (SortCriterion(COL_DUE_DATE, DESC),))

    assert _names(result) == ["com", "sem"]


def test_due_date_descending() -> None:
    rows = [_row("a", due=date(2030, 3, 1)), _row("b", due=date(2031, 1, 1))]

    result = sort_rows(rows, (SortCriterion(COL_DUE_DATE, DESC),))

    assert _names(result) == ["b", "a"]


def test_amount_sorts_by_cents_not_by_text() -> None:
    rows = [_row("mil", cents=100_000), _row("duzentos", cents=20_000)]

    result = sort_rows(rows, (SortCriterion(COL_AMOUNT, ASC),))

    assert _names(result) == ["duzentos", "mil"]


def test_installment_sorts_by_number_so_2_comes_before_10() -> None:
    rows = [_row("dez", number=10), _row("dois", number=2)]

    result = sort_rows(rows, (SortCriterion(COL_INSTALLMENT, ASC),))

    assert _names(result) == ["dois", "dez"]


def test_text_ignores_case_and_accents() -> None:
    rows = [_row("carlos"), _row("Ágata"), _row("bia")]

    result = sort_rows(rows, (SortCriterion(COL_NAME, ASC),))

    assert _names(result) == ["Ágata", "bia", "carlos"]


def test_status_follows_the_fixed_order_vencido_pendente_pago() -> None:
    rows = [
        _row("p", status="Pago"),
        _row("v", status="Vencido"),
        _row("n", status="Pendente"),
    ]

    result = sort_rows(rows, (SortCriterion(COL_STATUS, ASC),))

    assert _names(result) == ["v", "n", "p"]


def test_priority_follows_the_criteria_order() -> None:
    rows = [
        _row("a2", category="A", cents=2),
        _row("b1", category="B", cents=1),
        _row("a1", category="A", cents=1),
    ]
    state = (SortCriterion(COL_CATEGORY, ASC), SortCriterion(COL_AMOUNT, ASC))

    assert _names(sort_rows(rows, state)) == ["a1", "a2", "b1"]


def test_ties_keep_the_original_order_without_implicit_due_date() -> None:
    rows = [
        _row("primeiro", cents=5, due=date(2030, 9, 1)),
        _row("segundo", cents=5, due=date(2030, 1, 1)),
    ]

    result = sort_rows(rows, (SortCriterion(COL_AMOUNT, ASC),))

    assert _names(result) == ["primeiro", "segundo"]


def test_sort_rows_does_not_mutate_the_input() -> None:
    rows = [_row("b", cents=2), _row("a", cents=1)]

    sort_rows(rows, (SortCriterion(COL_AMOUNT, ASC),))

    assert _names(rows) == ["b", "a"]
