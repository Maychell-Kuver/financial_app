"""Tests that the Relatórios tables open as wide as their texts."""

from sqlalchemy.orm import Session, sessionmaker

from ui.windows.reports_page import ReportsPage
from ui.widgets.content_fit_table import ContentFitTable

_LONG_TEXT = "Uma categoria com um nome bastante comprido"


_PAGES: list[ReportsPage] = []  # keeps each page alive (children die with it)


def _page(session_factory: sessionmaker[Session]) -> ReportsPage:
    """A shown page, so its tables have their real (laid-out) widths."""
    from PySide6.QtWidgets import QApplication

    page = ReportsPage(session_factory=session_factory)
    page.resize(1600, 900)
    page.show()
    QApplication.processEvents()
    _PAGES.append(page)
    return page


def _tab_index(page: ReportsPage, text: str) -> int:
    """Index of the report-type tab labelled ``text``."""
    return next(i for i in range(page.group_tabs.count()) if page.group_tabs.tabText(i) == text)


def test_debtor_table_is_a_content_fit_table(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    assert isinstance(_page(session_factory).debtor_table, ContentFitTable)


def test_legend_is_a_content_fit_table(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    assert isinstance(_page(session_factory).legend, ContentFitTable)


def test_debtor_table_no_longer_stretches_its_columns(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    table = _page(session_factory).debtor_table

    assert table.horizontalHeader().stretchLastSection() is False


def test_debtor_header_em_aberto_counts_for_the_width(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    table = _page(session_factory).debtor_table

    needed = table.fontMetrics().horizontalAdvance("Em aberto")

    assert table.columnWidth(3) >= needed


def test_legend_column_fits_a_long_label(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    from PySide6.QtWidgets import QTableWidgetItem

    page = _page(session_factory)
    page.legend.setRowCount(1)
    page.legend.setItem(0, 0, QTableWidgetItem(_LONG_TEXT))
    page.legend.fit_columns()

    needed = page.legend.fontMetrics().horizontalAdvance(_LONG_TEXT)

    assert page.legend.columnWidth(0) >= needed


def test_legend_refits_when_the_grouping_changes_its_header(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    page = _page(session_factory)
    by_category = page.legend.columnWidth(0)

    page.group_tabs.setCurrentIndex(_tab_index(page, "Método de pagamento"))

    header_text = page.legend.horizontalHeaderItem(0).text()
    assert header_text == "Método"
    needed = page.legend.fontMetrics().horizontalAdvance(header_text)
    assert page.legend.columnWidth(0) >= needed
    assert by_category >= 0
