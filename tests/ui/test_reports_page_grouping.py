"""Headless Qt tests for the "Agrupar por" combo of ReportsPage."""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.spending_support import seed_spending

from ui.windows.reports_page import ReportsPage

_BY_METHOD_INDEX = 1


def _slice_labels(page: ReportsPage) -> list[str]:
    return [s.label() for s in page.chart.series.slices()]


def _seed_today(
    session_factory: sessionmaker[Session], category: str, amount: int, **kwargs: object
) -> None:
    today = date.today()
    seed_spending(
        session_factory,
        category=category,
        amount=amount,
        ref_month=today.month,
        ref_year=today.year,
        **kwargs,  # type: ignore[arg-type]
    )


def test_combo_offers_both_groupings_and_defaults_to_category(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    page = ReportsPage(session_factory=session_factory)

    items = [page.group_combo.itemText(i) for i in range(page.group_combo.count())]
    # The creditor grouping ("Quem devo (em aberto)") is sorted last, so the
    # indexes of the first two options stay as they were.
    assert items == ["Categoria", "Método de pagamento", "Quem devo (em aberto)"]
    assert page.group_combo.currentIndex() == 0


def test_switching_to_method_regroups_chart_and_legend(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    _seed_today(session_factory, "Mercado", 7_500)
    _seed_today(session_factory, "Lazer", 2_500, method=("Dinheiro", "cash"))
    page = ReportsPage(session_factory=session_factory)
    assert _slice_labels(page) == ["Mercado", "Lazer"]

    page.group_combo.setCurrentIndex(_BY_METHOD_INDEX)

    assert _slice_labels(page) == ["Pix", "Dinheiro"]
    # Contract change (payment-method dropdown): the row now carries the ▸ mark.
    assert page.legend.item(0, 0).text() == "▸ Pix"
    assert page.legend.item(0, 1).text() == "R$ 75,00"


def test_legend_header_follows_the_grouping(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    page = ReportsPage(session_factory=session_factory)
    assert page.legend.horizontalHeaderItem(0).text() == "Categoria"

    page.group_combo.setCurrentIndex(_BY_METHOD_INDEX)
    assert page.legend.horizontalHeaderItem(0).text() == "Método"

    page.group_combo.setCurrentIndex(0)
    assert page.legend.horizontalHeaderItem(0).text() == "Categoria"


def test_card_modalities_are_separate_slices_in_the_page(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    card = ("Nubank", "card")
    _seed_today(session_factory, "Mercado", 8_000, method=card, modality="credit")
    _seed_today(session_factory, "Mercado", 3_000, method=card, modality="debit")
    page = ReportsPage(session_factory=session_factory)

    page.group_combo.setCurrentIndex(_BY_METHOD_INDEX)

    assert _slice_labels(page) == ["Nubank (crédito)", "Nubank (débito)"]


def test_period_and_debtor_switch_still_apply_in_method_mode(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_spending(session_factory, category="Mercado", amount=1_000, ref_month=1, ref_year=2036)
    seed_spending(
        session_factory,
        category="Mercado",
        amount=2_000,
        ref_month=2,
        ref_year=2036,
        method=("Dinheiro", "cash"),
    )
    page = ReportsPage(session_factory=session_factory)
    page.group_combo.setCurrentIndex(_BY_METHOD_INDEX)

    page.selector.year_spin.setValue(2036)
    page.selector.set_month(1)
    assert _slice_labels(page) == ["Pix"]

    page.selector.set_month(2)
    page.consider_debtors_check.setChecked(True)
    assert _slice_labels(page) == ["Dinheiro"]


def test_empty_state_in_both_modes(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    page = ReportsPage(session_factory=session_factory)
    assert not page.empty_label.isHidden()

    page.group_combo.setCurrentIndex(_BY_METHOD_INDEX)

    assert not page.empty_label.isHidden()
    assert page.chart.isHidden()
    assert page.legend.rowCount() == 0
