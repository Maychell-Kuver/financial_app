"""Pessoa column of the expenses table (RED-first tests).

Rule: the cell names who the expense belongs to. The debtor when there is one,
else the owner; the ``—`` marker stays for a debtor-required category without a
debtor (inconsistent data) and for an id missing from the lookup. The column
also drives the filter, the sort and the rateio summary.
"""

from datetime import date

from PySide6.QtWidgets import QLabel
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Expense, Installment

from tests.ui.test_installment_debtor_column import _seed_three_expenses
from ui.dto import InstallmentRow
from ui.expense_filter import ExpenseFilter, apply_filter, empty_message, filter_options
from ui.expense_grouping import group_rows
from ui.expense_sort import COL_DEBTOR, SortCriterion, SortDirection, sort_rows
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_list import (
    InstallmentListViewModel,
    RefLookup,
    map_installment_to_row,
    resolve_person_label,
)
from ui.widgets.expense_filter_bar import ExpenseFilterBar
from ui.windows._expense_row_text import row_texts
from ui.windows.main_window import _COLUMN_HEADERS, MainWindow

_MARKER = "—"
_PERSON_COLUMN = 6


def _expense(category_id: int, debtor_id: int | None, owner_id: int = 1) -> Expense:
    return Expense(
        name="Gasto",
        total_amount=10_000,
        ref_month=3,
        ref_year=2030,
        person_id=owner_id,
        category_id=category_id,
        payment_method_id=1,
        total_installments=1,
        debtor_id=debtor_id,
    )


def _refs() -> RefLookup:
    """Category 7 requires a debtor; 8 does not; person 1 'Ana', person 5 'Bia'."""
    return RefLookup(
        payment_methods={1: "Pix"},
        categories={7: "Devem", 8: "Mercado"},
        people={1: "Ana", 5: "Bia"},
        debtor_required_category_ids=frozenset({7}),
    )


def _row(
    name: str = "Gasto",
    *,
    person: str = "",
    group_id: int | None = None,
    participant: str = "",
    number: int = 1,
    installment_id: int = 1,
) -> InstallmentRow:
    return InstallmentRow(
        name=name,
        installment_label=f"{number}/3",
        amount_display="R$ 10,00",
        due_date_display="10/03/2030",
        payment_method_label="Pix",
        category_label="Mercado",
        status="Pendente",
        amount_cents=1_000,
        due_date=date(2030, 3, 10),
        installment_number=number,
        installment_id=installment_id,
        group_id=group_id,
        participant_label=participant,
        person_label=person,
    )


# --- resolve_person_label ------------------------------------------------------


def test_person_is_the_debtor_when_there_is_one() -> None:
    assert resolve_person_label(_expense(8, 5), _refs()) == "Bia"


def test_person_is_the_owner_when_there_is_no_debtor() -> None:
    assert resolve_person_label(_expense(8, None, owner_id=1), _refs()) == "Ana"


def test_person_is_the_marker_when_required_category_has_no_debtor() -> None:
    assert resolve_person_label(_expense(7, None), _refs()) == _MARKER


def test_person_is_the_marker_when_the_debtor_id_is_unknown() -> None:
    assert resolve_person_label(_expense(8, 99), _refs()) == _MARKER


def test_person_is_the_marker_when_the_owner_id_is_unknown() -> None:
    assert resolve_person_label(_expense(8, None, owner_id=99), _refs()) == _MARKER


# --- mapping and view model ----------------------------------------------------


def test_map_installment_to_row_carries_person_label() -> None:
    installment = Installment(
        expense_id=1, number=1, amount=10_000, due_date=date(2030, 3, 10)
    )

    row = map_installment_to_row(
        installment,
        _expense(8, 5),
        "Pix",
        "Mercado",
        0,
        date(2030, 3, 1),
        person_label="Bia",
    )

    assert row.person_label == "Bia"


def test_map_installment_to_row_defaults_person_label_to_empty() -> None:
    installment = Installment(
        expense_id=1, number=1, amount=10_000, due_date=date(2030, 3, 10)
    )

    row = map_installment_to_row(
        installment, _expense(8, None), "Pix", "Mercado", 0, date(2030, 3, 1)
    )

    assert row.person_label == ""


def test_rows_for_period_fill_person_label_per_rule(session: Session) -> None:
    refs = _seed_three_expenses(session)

    rows = InstallmentListViewModel(session, refs).rows_for_period(2030, 3)

    assert {r.name: r.person_label for r in rows} == {
        "A": "Caio",
        "B": _MARKER,
        "C": "Ana",
    }


# --- cell text -----------------------------------------------------------------


def test_row_texts_show_the_person_in_the_sixth_column() -> None:
    texts = row_texts(_row(person="Ana"), set())

    assert texts[_PERSON_COLUMN] == "Ana"


def test_a_rateio_part_shows_its_person_in_the_cell() -> None:
    part = _row(group_id=7, person="Richard", participant="Richard")

    assert row_texts(part, set())[_PERSON_COLUMN] == "Richard"


def test_a_rateio_summary_shows_every_participant_in_the_cell() -> None:
    parts = [
        _row(group_id=7, person="Maychell", installment_id=1),
        _row(group_id=7, person="Richard", installment_id=2),
    ]

    summary = group_rows(parts)[0]

    assert row_texts(summary, set())[_PERSON_COLUMN] == "Maychell; Richard"


# --- grouping summary ----------------------------------------------------------


def test_summary_person_joins_all_participants_owner_included() -> None:
    parts = [
        _row(group_id=7, person="Maychell", installment_id=1),
        _row(group_id=7, person="Vitória", installment_id=2),
        _row(group_id=7, person="Richard", installment_id=3),
    ]

    assert group_rows(parts)[0].person_label == "Maychell; Vitória; Richard"


def test_summary_person_of_a_single_visible_part_is_that_part() -> None:
    only = [_row(group_id=7, person="Vitória")]

    assert group_rows(only)[0].person_label == "Vitória"


# --- sort ----------------------------------------------------------------------


def test_sorting_the_person_column_uses_person_label() -> None:
    rows = [_row("b", person="Beto"), _row("a", person="Ana"), _row("c", person="Caio")]
    state = (SortCriterion(COL_DEBTOR, SortDirection.ASC),)

    assert [r.name for r in sort_rows(rows, state)] == ["a", "b", "c"]


# --- filter --------------------------------------------------------------------


def test_filter_matches_the_person_label() -> None:
    rows = [_row("a", person="Ana"), _row("b", person="Beto"), _row("c", person="Ana")]

    result = apply_filter(rows, ExpenseFilter(debtor="Ana"))

    assert [r.name for r in result] == ["a", "c"]


def test_filter_options_list_the_distinct_people() -> None:
    rows = [_row("a", person="Beto"), _row("b", person="Ana"), _row("c", person="Ana")]

    assert filter_options(rows).debtors == ("Ana", "Beto")


def test_empty_message_names_the_pessoa_field() -> None:
    assert "Pessoa: Ana" in empty_message(ExpenseFilter(debtor="Ana"))


def test_filter_bar_titles_the_combo_pessoa(qt_app: object) -> None:
    bar = ExpenseFilterBar()

    titles = [label.text() for label in bar.findChildren(QLabel)]

    assert "Pessoa:" in titles
    assert "Devedor:" not in titles


# --- main window ---------------------------------------------------------------


def test_main_window_header_is_pessoa() -> None:
    assert _COLUMN_HEADERS[_PERSON_COLUMN] == "Pessoa"


def test_main_window_person_cells_follow_rule(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    with unit_of_work(session_factory) as session:
        _seed_three_expenses(session)
    window = MainWindow(session_factory=session_factory)
    window.selector.year_spin.setValue(2030)
    window.selector.set_month(3)

    cells = {
        window.table.item(r, 0).text(): window.table.item(r, _PERSON_COLUMN).text()
        for r in range(window.table.rowCount())
    }

    assert cells == {"A": "Caio", "B": _MARKER, "C": "Ana"}
