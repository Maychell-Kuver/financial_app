"""Headless Qt tests for ui.windows.reports_page.ReportsPage."""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.spending_support import seed_spending

from ui.windows.reports_page import ReportsPage


def _legend_rows(page: ReportsPage) -> list[tuple[str, str, str]]:
    table = page.legend
    return [
        tuple(table.item(row, col).text() for col in range(3))
        for row in range(table.rowCount())
    ]


def test_selector_defaults_to_current_period(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    today = date.today()
    page = ReportsPage(session_factory=session_factory)

    assert page.selector.selected_year() == today.year
    assert page.selector.selected_month() == today.month


def test_shows_chart_and_legend_with_data(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    today = date.today()
    seed_spending(
        session_factory, category="Mercado", amount=7_500, ref_month=today.month, ref_year=today.year
    )
    seed_spending(
        session_factory, category="Lazer", amount=2_500, ref_month=today.month, ref_year=today.year
    )

    page = ReportsPage(session_factory=session_factory)

    assert [s.label() for s in page.chart.series.slices()] == ["Mercado", "Lazer"]
    assert _legend_rows(page) == [
        ("Mercado", "R$ 75,00", "75,0%"),
        ("Lazer", "R$ 25,00", "25,0%"),
    ]
    assert not page.chart.isHidden()
    assert page.empty_label.isHidden()


def test_shows_empty_message_without_data(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    page = ReportsPage(session_factory=session_factory)

    assert page.empty_label.text() == "Sem gastos no período"
    assert not page.empty_label.isHidden()
    assert page.chart.isHidden()
    assert page.legend.rowCount() == 0


def test_reloads_when_period_changes(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_spending(session_factory, category="Mercado", amount=1_000, ref_month=1, ref_year=2032)
    seed_spending(session_factory, category="Lazer", amount=2_000, ref_month=2, ref_year=2032)
    page = ReportsPage(session_factory=session_factory)

    page.selector.year_spin.setValue(2032)
    page.selector.month_combo.setCurrentIndex(0)
    assert [s.label() for s in page.chart.series.slices()] == ["Mercado"]

    page.selector.month_combo.setCurrentIndex(1)
    assert [s.label() for s in page.chart.series.slices()] == ["Lazer"]


def test_includes_debtor_expenses(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    today = date.today()
    seed_spending(
        session_factory, category="Mercado", amount=4_000, ref_month=today.month, ref_year=today.year
    )
    seed_spending(
        session_factory,
        category="Lazer",
        amount=6_000,
        ref_month=today.month,
        ref_year=today.year,
        debtor="Bob",
    )

    page = ReportsPage(session_factory=session_factory)

    assert [s.label() for s in page.chart.series.slices()] == ["Lazer", "Mercado"]


def test_reload_picks_up_new_expenses(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    today = date.today()
    page = ReportsPage(session_factory=session_factory)
    assert page.legend.rowCount() == 0

    seed_spending(
        session_factory, category="Mercado", amount=1_000, ref_month=today.month, ref_year=today.year
    )
    page.reload()

    assert page.legend.rowCount() == 1
    assert page.empty_label.isHidden()
