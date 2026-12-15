"""ReportsPage: the donut legend shows the open debtor amount; the table keeps all."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.debtor_report_support import pay_installment
from tests.ui.spending_support import seed_spending

from ui.windows.reports_page import ReportsPage

YEAR, MONTH = 2039, 12


def _seed_partly_paid(session_factory: sessionmaker[Session]) -> None:
    seed_spending(
        session_factory,
        category="Devem",
        amount=36_120,
        ref_month=MONTH,
        ref_year=YEAR,
        debtor="Cabuei",
        name="d1",
    )
    pay_installment(
        session_factory, year=YEAR, month=MONTH, expense_name="d1", amount=18_500
    )


def _open_page(session_factory: sessionmaker[Session]) -> ReportsPage:
    page = ReportsPage(session_factory=session_factory)
    page.selector.year_spin.setValue(YEAR)
    page.selector.set_month(MONTH)
    return page


def test_legend_shows_only_the_open_amount(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    _seed_partly_paid(session_factory)

    page = _open_page(session_factory)

    assert page.legend.item(0, 0).text() == "Devem"
    assert page.legend.item(0, 1).text() == "R$ 176,20"


def test_debtor_table_still_shows_total_paid_and_open(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    _seed_partly_paid(session_factory)

    page = _open_page(session_factory)

    row = [page.debtor_table.item(0, c).text() for c in range(4)]
    assert row == ["▸ Cabuei", "R$ 361,20", "R$ 185,00", "R$ 176,20"]
