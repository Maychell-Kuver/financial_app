"""ReportsPage: the "Por devedor" table next to the donut."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.debtor_report_support import pay_installment
from tests.ui.spending_support import seed_spending

from ui.windows.reports_page import ReportsPage

YEAR = 2037
EMPTY_TEXT = "Sem devedores no período"


def _owe(
    session_factory: sessionmaker[Session], debtor: str, amount: int, name: str, month: int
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


def _rows(page: ReportsPage) -> list[tuple[str, str, str, str]]:
    table = page.debtor_table
    return [
        tuple(table.item(r, c).text() for c in range(4))  # type: ignore[misc]
        for r in range(table.rowCount())
    ]


def _open_page(session_factory: sessionmaker[Session], month: int) -> ReportsPage:
    page = ReportsPage(session_factory=session_factory)
    page.selector.year_spin.setValue(YEAR)
    page.selector.set_month(month)
    return page


def test_table_has_the_four_headers(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    page = ReportsPage(session_factory=session_factory)

    headers = [
        page.debtor_table.horizontalHeaderItem(c).text() for c in range(4)
    ]

    assert headers == ["Devedor", "Total", "Pago", "Em aberto"]


def test_table_lists_debtors_and_a_totals_row(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    _owe(session_factory, "Bruno", 30_000, "b1", month=3)
    _owe(session_factory, "Carla", 5_000, "c1", month=3)
    pay_installment(session_factory, year=YEAR, month=3, expense_name="b1", amount=10_000)

    page = _open_page(session_factory, 3)

    assert _rows(page) == [
        ("▸ Bruno", "R$ 300,00", "R$ 100,00", "R$ 200,00"),
        ("▸ Carla", "R$ 50,00", "R$ 0,00", "R$ 50,00"),
        ("Total", "R$ 350,00", "R$ 100,00", "R$ 250,00"),
    ]
    assert page.debtor_empty_label.isHidden()
    assert not page.debtor_table.isHidden()


def test_changing_month_reloads_the_table(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    _owe(session_factory, "Bruno", 1_000, "b1", month=3)
    _owe(session_factory, "Carla", 2_000, "c1", month=4)
    page = _open_page(session_factory, 3)
    assert [r[0] for r in _rows(page)][:1] == ["▸ Bruno"]

    page.selector.set_month(4)

    assert [r[0] for r in _rows(page)][:1] == ["▸ Carla"]


def test_empty_month_shows_message_and_hides_table(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    page = _open_page(session_factory, 7)

    assert page.debtor_empty_label.text() == EMPTY_TEXT
    assert not page.debtor_empty_label.isHidden()
    assert page.debtor_table.isHidden()


def test_reload_picks_up_new_debtor_expenses(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    page = _open_page(session_factory, 8)
    assert _rows(page) == []

    _owe(session_factory, "Bruno", 1_000, "b1", month=8)
    page.reload()

    assert _rows(page)[0][0] == "▸ Bruno"
