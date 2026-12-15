"""flatten_debtors: the per-debtor table as a dropdown (pure, no Qt)."""

from ui.debtor_tree import DebtorTableRow, flatten_debtors
from ui.viewmodels.debtor_report import DebtorExpenseRow, DebtorReport, DebtorRow

BRUNO = ("debtor", 2)
CARLA = ("debtor", 3)


def _bruno() -> DebtorRow:
    expenses = (
        DebtorExpenseRow.build("b1", 20_000, 10_000),
        DebtorExpenseRow.build("b2 2/3", 10_000, 0),
    )
    return DebtorRow.build("Bruno", 30_000, 10_000, debtor_id=2, expenses=expenses)


def _carla() -> DebtorRow:
    return DebtorRow.build(
        "Carla", 5_000, 0, debtor_id=3, expenses=(DebtorExpenseRow.build("c1", 5_000, 0),)
    )


def _report() -> DebtorReport:
    rows = [_bruno(), _carla()]
    return DebtorReport(rows=rows, totals=DebtorRow.build("Total", 35_000, 10_000))


def _firsts(rows: list[DebtorTableRow]) -> list[str]:
    return [row.texts[0] for row in rows]


def test_everything_closed_shows_marked_debtors_and_the_total() -> None:
    rows = flatten_debtors(_report(), set())

    assert _firsts(rows) == ["▸ Bruno", "▸ Carla", "Total"]
    assert [row.key for row in rows] == [BRUNO, CARLA, None]


def test_an_open_debtor_is_followed_by_its_indented_expenses() -> None:
    rows = flatten_debtors(_report(), {BRUNO})

    assert _firsts(rows) == ["▾ Bruno", "      b1", "      b2 2/3", "▸ Carla", "Total"]
    assert rows[1].texts == ("      b1", "R$ 200,00", "R$ 100,00", "R$ 100,00")
    assert rows[2].texts[1:] == ("R$ 100,00", "R$ 0,00", "R$ 100,00")


def test_several_debtors_can_be_open_at_once() -> None:
    rows = flatten_debtors(_report(), {BRUNO, CARLA})

    assert _firsts(rows) == [
        "▾ Bruno", "      b1", "      b2 2/3", "▾ Carla", "      c1", "Total",
    ]


def test_a_debtor_without_expenses_or_id_has_no_mark() -> None:
    plain = DebtorReport(rows=[DebtorRow.build("Bruno", 1_000, 0)], totals=None)

    rows = flatten_debtors(plain, set())

    assert [(row.texts[0], row.key) for row in rows] == [("Bruno", None)]


def test_only_the_total_row_is_bold_and_children_cannot_be_opened() -> None:
    rows = flatten_debtors(_report(), {BRUNO})

    assert [row.bold for row in rows] == [False, False, False, False, True]
    assert [row.key for row in rows[1:3]] == [None, None]


def test_a_report_without_rows_has_no_table_rows() -> None:
    assert flatten_debtors(DebtorReport(rows=[], totals=None), set()) == []
