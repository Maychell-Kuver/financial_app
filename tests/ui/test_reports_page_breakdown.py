"""Headless Qt tests for the category dropdown in the ReportsPage legend."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.breakdown_support import MONTH, YEAR, seed_casa

from ui.windows.reports_page import ReportsPage

_BY_METHOD_INDEX = 1


def _page(session_factory: sessionmaker[Session]) -> ReportsPage:
    page = ReportsPage(session_factory=session_factory)
    page.selector.year_spin.setValue(YEAR)
    page.selector.set_month(MONTH)
    return page


def _names(page: ReportsPage) -> list[str]:
    table = page.legend
    return [table.item(row, 0).text() for row in range(table.rowCount())]


def _click(page: ReportsPage, label: str) -> None:
    row = _names(page).index(label)
    page.legend.cellClicked.emit(row, 0)


def test_a_category_with_items_starts_collapsed_with_a_mark(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_casa(session_factory)

    page = _page(session_factory)

    assert _names(page) == ["▸ Casa"]


def test_click_expands_the_groups_and_click_again_collapses(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_casa(session_factory)
    page = _page(session_factory)

    _click(page, "▸ Casa")
    assert _names(page) == [
        "▾ Casa",
        "      ▸ Besteira",
        "      ▸ Dieta",
        "      Sem itens detalhados",
    ]

    _click(page, "▾ Casa")
    assert _names(page) == ["▸ Casa"]


def test_click_on_a_group_shows_its_subgroups_with_amounts(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_casa(session_factory)
    page = _page(session_factory)
    _click(page, "▸ Casa")

    _click(page, "      ▸ Dieta")

    assert _names(page)[3:5] == ["            Carne", "            Carboidrato"]
    assert page.legend.item(3, 1).text() == "R$ 20,00"
    assert page.legend.item(3, 2).text() == "28,6%"  # of the category total


def test_only_category_rows_have_a_color_swatch(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_casa(session_factory)
    page = _page(session_factory)
    _click(page, "▸ Casa")

    assert not page.legend.item(0, 0).icon().isNull()
    assert page.legend.item(1, 0).icon().isNull()


def test_clicking_a_row_without_a_mark_does_nothing(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_casa(session_factory)
    page = _page(session_factory)
    _click(page, "▸ Casa")

    _click(page, "      Sem itens detalhados")

    assert len(_names(page)) == 4


def test_the_open_state_survives_a_reload(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_casa(session_factory)
    page = _page(session_factory)
    _click(page, "▸ Casa")

    page.reload()

    assert _names(page)[0] == "▾ Casa"


def test_switching_the_grouping_closes_every_dropdown(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_casa(session_factory)
    page = _page(session_factory)
    _click(page, "▸ Casa")

    page.group_combo.setCurrentIndex(_BY_METHOD_INDEX)
    page.group_combo.setCurrentIndex(0)

    assert _names(page) == ["▸ Casa"]


# Contract change (payment-method dropdown): this legend used to be flat ("Pix").
# Each method now opens into its categories, and stops there.
def test_payment_method_legend_opens_into_its_categories(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_casa(session_factory)
    page = _page(session_factory)

    page.group_combo.setCurrentIndex(_BY_METHOD_INDEX)
    assert _names(page) == ["▸ Pix"]

    _click(page, "▸ Pix")
    assert _names(page) == ["▾ Pix", "      Casa"]

    _click(page, "▾ Pix")
    assert _names(page) == ["▸ Pix"]
