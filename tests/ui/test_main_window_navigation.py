"""Headless Qt tests for the MainWindow bottom navigation (Gastos / Relatórios)."""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.spending_support import seed_spending

from ui.windows.main_window import MainWindow


def test_opens_on_expenses_page(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)

    assert window.stack.currentIndex() == 0
    assert window.nav_bar.current_index() == 0


def test_clicking_reports_shows_reports_page(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)

    window.nav_bar.reports_button.click()

    assert window.stack.currentIndex() == 1
    assert window.stack.currentWidget() is window.reports_page


def test_clicking_expenses_returns_to_table(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)
    window.nav_bar.reports_button.click()

    window.nav_bar.expenses_button.click()

    assert window.stack.currentIndex() == 0
    assert window.table.parent() is window.stack.currentWidget()
    assert window.selector.parent() is window.stack.currentWidget()


def test_opening_reports_reloads_the_chart(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    today = date.today()
    window = MainWindow(session_factory=session_factory)
    assert window.reports_page.legend.rowCount() == 0

    seed_spending(
        session_factory, category="Mercado", amount=1_000, ref_month=today.month, ref_year=today.year
    )
    window.nav_bar.reports_button.click()

    assert window.reports_page.legend.rowCount() == 1


def test_public_attributes_are_preserved(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)

    for name in (
        "selector",
        "table",
        "launch_action",
        "cards_action",
        "vouchers_action",
        "people_action",
    ):
        assert hasattr(window, name), name


def test_menu_bar_is_kept(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)

    titles = [action.text() for action in window.menuBar().actions()]

    assert titles == ["Gastos", "Cadastros"]
