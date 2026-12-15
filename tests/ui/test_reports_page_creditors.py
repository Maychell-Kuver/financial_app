"""ReportsPage: the "Quem devo (em aberto)" grouping of the donut.

The creditor donut obeys the selected month like the other groupings. A
creditor's dropdown lists its open installments; selecting one and clicking
"Marcar paga" pays it on the chosen date. The pay controls only show in this
grouping.
"""

from datetime import date

from PySide6.QtCore import QDate
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.creditor_support import payments_of, seed_debt
from ui.windows.reports_page import ReportsPage

SessionFactory = sessionmaker[Session]
GROUPING_TEXT = "Quem devo (em aberto)"


def _tab_index(page: ReportsPage, text: str) -> int:
    for index in range(page.group_tabs.count()):
        if page.group_tabs.tabText(index) == text:
            return index
    return -1


def _page(session_factory: SessionFactory, month: int = 2) -> ReportsPage:
    page = ReportsPage(session_factory=session_factory)
    page.selector.year_spin.setValue(2037)
    page.selector.set_month(month)
    index = _tab_index(page, GROUPING_TEXT)
    assert index >= 0, f"grouping {GROUPING_TEXT!r} not offered"
    page.group_tabs.setCurrentIndex(index)
    return page


def _legend(page: ReportsPage) -> list[tuple[str, str, str]]:
    return [
        tuple(page.legend.item(r, c).text() for c in range(3))
        for r in range(page.legend.rowCount())
    ]


def _slice_labels(page: ReportsPage) -> list[str]:
    return [s.label() for s in page.chart.series.slices()]


def test_tabs_offer_the_creditor_grouping_last(
    qt_app: object, session_factory: SessionFactory
) -> None:
    page = ReportsPage(session_factory=session_factory)

    items = [page.group_tabs.tabText(i) for i in range(page.group_tabs.count())]

    assert items == ["Categoria", "Método de pagamento", GROUPING_TEXT]


def test_chart_and_legend_show_creditors_of_the_selected_month(
    qt_app: object, session_factory: SessionFactory
) -> None:
    seed_debt(session_factory, creditor="Matheus", months=(1, 2, 3), amount=30_000)
    seed_debt(session_factory, creditor="Ana", name="Curso", months=(1,), amount=10_000)

    page = _page(session_factory, month=2)

    assert _slice_labels(page) == ["Matheus"]
    assert _legend(page) == [("▸ Matheus", "R$ 300,00", "100,0%")]
    assert page.legend.horizontalHeaderItem(0).text() == "Credor"


def test_changing_the_month_reloads_the_creditor_donut(
    qt_app: object, session_factory: SessionFactory
) -> None:
    seed_debt(session_factory, creditor="Matheus", months=(1, 2), amount=30_000)
    seed_debt(session_factory, creditor="Ana", name="Curso", months=(2,), amount=10_000)
    page = _page(session_factory, month=1)
    assert _slice_labels(page) == ["Matheus"]

    page.selector.set_month(2)

    assert _slice_labels(page) == ["Matheus", "Ana"]


def test_a_month_without_open_debts_shows_the_empty_message(
    qt_app: object, session_factory: SessionFactory
) -> None:
    seed_debt(session_factory, months=(1,))

    page = _page(session_factory, month=5)

    assert not page.empty_label.isHidden()
    assert page.legend.isHidden() and page.chart.isHidden()


def test_clicking_a_creditor_opens_payment_info_and_installments(
    qt_app: object, session_factory: SessionFactory
) -> None:
    seed_debt(session_factory, payment_info="Pix: 123", name="Moto", months=(2,))
    page = _page(session_factory, month=2)

    page.legend.cellClicked.emit(0, 0)

    assert [row[0].strip() for row in _legend(page)] == [
        "▾ Matheus",
        "Como pagar: Pix: 123",
        "Moto (11/02/2037)",
    ]


def test_pay_controls_show_only_in_the_creditor_grouping(
    qt_app: object, session_factory: SessionFactory
) -> None:
    page = ReportsPage(session_factory=session_factory)
    assert page.mark_paid_button.isHidden() and page.pay_date_edit.isHidden()

    page.group_tabs.setCurrentIndex(_tab_index(page, GROUPING_TEXT))
    assert not page.mark_paid_button.isHidden() and not page.pay_date_edit.isHidden()

    page.group_tabs.setCurrentIndex(0)
    assert page.mark_paid_button.isHidden() and page.pay_date_edit.isHidden()


def test_mark_paid_pays_the_selected_installment_on_the_chosen_date(
    qt_app: object, session_factory: SessionFactory
) -> None:
    [installment_id] = seed_debt(session_factory, payment_info="", months=(2,))
    page = _page(session_factory, month=2)
    page.legend.cellClicked.emit(0, 0)
    page.pay_date_edit.setDate(QDate(2037, 2, 5))

    page.legend.selectRow(1)  # the installment row
    page.mark_paid_button.click()

    assert [p.date for p in payments_of(session_factory, installment_id)] == [date(2037, 2, 5)]
    assert _slice_labels(page) == []  # nothing left open this month


def test_mark_paid_ignores_a_creditor_row(
    qt_app: object, session_factory: SessionFactory
) -> None:
    [installment_id] = seed_debt(session_factory, months=(2,))
    page = _page(session_factory, month=2)

    page.legend.selectRow(0)
    page.mark_paid_button.click()

    assert payments_of(session_factory, installment_id) == []


def test_other_groupings_keep_the_legend_unselectable(
    qt_app: object, session_factory: SessionFactory
) -> None:
    from PySide6.QtWidgets import QAbstractItemView

    page = ReportsPage(session_factory=session_factory)

    assert page.legend.selectionMode() == QAbstractItemView.SelectionMode.NoSelection
    page.group_tabs.setCurrentIndex(_tab_index(page, GROUPING_TEXT))
    assert page.legend.selectionMode() == QAbstractItemView.SelectionMode.SingleSelection
    page.group_tabs.setCurrentIndex(0)
    assert page.legend.selectionMode() == QAbstractItemView.SelectionMode.NoSelection
