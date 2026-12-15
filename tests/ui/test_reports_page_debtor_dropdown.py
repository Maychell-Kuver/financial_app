"""ReportsPage: a click on a debtor row lists the expenses that debtor owes."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.debtor_report_support import pay_installment
from tests.ui.spending_support import seed_spending

from ui.windows.reports_page import ReportsPage

YEAR = 2042


def _owe(
    session_factory: sessionmaker[Session], debtor: str, amount: int, name: str, month: int = 3
) -> None:
    seed_spending(
        session_factory,
        category="Mercado",
        amount=amount,
        ref_month=month,
        ref_year=YEAR,
        debtor=debtor,
        name=name,
    )


def _seed_two_debtors(session_factory: sessionmaker[Session]) -> None:
    _owe(session_factory, "Bruno", 30_000, "b1")
    _owe(session_factory, "Bruno", 10_000, "b2")
    _owe(session_factory, "Carla", 5_000, "c1")
    pay_installment(session_factory, year=YEAR, month=3, expense_name="b1", amount=10_000)


def _page(session_factory: sessionmaker[Session], month: int = 3) -> ReportsPage:
    page = ReportsPage(session_factory=session_factory)
    page.selector.year_spin.setValue(YEAR)
    page.selector.set_month(month)
    return page


def _names(page: ReportsPage) -> list[str]:
    table = page.debtor_table
    return [table.item(row, 0).text() for row in range(table.rowCount())]


def _click(page: ReportsPage, label: str) -> None:
    page.debtor_table.cellClicked.emit(_names(page).index(label), 0)


def test_debtors_start_closed_with_a_mark(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    _seed_two_debtors(session_factory)

    page = _page(session_factory)

    assert _names(page) == ["▸ Bruno", "▸ Carla", "Total"]


def test_click_opens_the_expenses_with_total_paid_and_open(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    _seed_two_debtors(session_factory)
    page = _page(session_factory)

    _click(page, "▸ Bruno")

    table = page.debtor_table
    assert _names(page) == ["▾ Bruno", "      b1", "      b2", "▸ Carla", "Total"]
    assert [table.item(1, c).text() for c in range(4)] == [
        "      b1", "R$ 300,00", "R$ 100,00", "R$ 200,00",
    ]


def test_a_second_click_closes_it(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    _seed_two_debtors(session_factory)
    page = _page(session_factory)
    _click(page, "▸ Bruno")

    _click(page, "▾ Bruno")

    assert _names(page) == ["▸ Bruno", "▸ Carla", "Total"]


def test_clicking_an_expense_or_the_total_does_nothing(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    _seed_two_debtors(session_factory)
    page = _page(session_factory)
    _click(page, "▸ Bruno")
    before = _names(page)

    _click(page, "      b1")
    _click(page, "Total")

    assert _names(page) == before


def test_several_debtors_can_stay_open(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    _seed_two_debtors(session_factory)
    page = _page(session_factory)

    _click(page, "▸ Bruno")
    _click(page, "▸ Carla")

    assert _names(page) == [
        "▾ Bruno", "      b1", "      b2", "▾ Carla", "      c1", "Total",
    ]


def test_the_open_state_survives_reload_and_a_month_change(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    _seed_two_debtors(session_factory)
    _owe(session_factory, "Carla", 1_000, "c-april", month=4)
    page = _page(session_factory)
    _click(page, "▸ Bruno")

    page.reload()
    assert _names(page)[0] == "▾ Bruno"

    page.selector.set_month(4)
    page.selector.set_month(3)
    assert _names(page)[0] == "▾ Bruno"


def test_only_the_total_row_is_bold(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    _seed_two_debtors(session_factory)
    page = _page(session_factory)
    _click(page, "▸ Bruno")

    bold = [page.debtor_table.item(r, 0).font().bold() for r in range(5)]

    assert bold == [False, False, False, False, True]
