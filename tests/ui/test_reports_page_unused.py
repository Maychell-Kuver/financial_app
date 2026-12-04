"""ReportsPage: unused salary/Vale slices, debtor checkbox and overspend warning."""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import seed_person
from tests.ui.spending_support import seed_spending

from ui.widgets.chart_palette import SALARY_UNUSED_COLOR
from ui.windows.reports_page import ReportsPage

CHECKBOX_TEXT = "Considerar o que devem no cálculo de dinheiro/vale não usado?"
SALARY_LABEL = "Parte do Salário não usada"


def _spend(session_factory: sessionmaker[Session], amount: int, **kwargs: object) -> None:
    today = date.today()
    seed_spending(
        session_factory,
        category="Mercado",
        amount=amount,
        ref_month=today.month,
        ref_year=today.year,
        **kwargs,  # type: ignore[arg-type]
    )


def _legend(page: ReportsPage) -> list[tuple[str, str, str]]:
    table = page.legend
    return [
        tuple(table.item(row, col).text() for col in range(3))
        for row in range(table.rowCount())
    ]


def test_checkbox_has_exact_text_and_starts_unchecked(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    page = ReportsPage(session_factory=session_factory)

    assert page.consider_debtors_check.text() == CHECKBOX_TEXT
    assert not page.consider_debtors_check.isChecked()


def test_legend_shows_unused_salary_with_light_blue_swatch(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, 10_000)

    page = ReportsPage(session_factory=session_factory)

    assert _legend(page) == [
        ("Mercado", "R$ 100,00", "10,0%"),
        (SALARY_LABEL, "R$ 900,00", "90,0%"),
    ]
    icon = page.legend.item(1, 0).icon()
    assert icon.pixmap(14, 14).toImage().pixelColor(0, 0).name() == SALARY_UNUSED_COLOR
    assert [s.label() for s in page.chart.series.slices()] == ["Mercado", SALARY_LABEL]


def test_toggling_checkbox_reloads_with_debtor_bills(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, 10_000)
    _spend(session_factory, 30_000, debtor="Bob")
    page = ReportsPage(session_factory=session_factory)
    assert _legend(page)[-1][:2] == (SALARY_LABEL, "R$ 900,00")

    page.consider_debtors_check.setChecked(True)

    assert _legend(page)[-1][:2] == (SALARY_LABEL, "R$ 600,00")

    page.consider_debtors_check.setChecked(False)

    assert _legend(page)[-1][:2] == (SALARY_LABEL, "R$ 900,00")


def test_warning_is_shown_on_overspend_and_hidden_otherwise(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    page = ReportsPage(session_factory=session_factory)
    assert page.warning_label.isHidden()

    _spend(session_factory, 120_000)
    page.reload()

    assert not page.warning_label.isHidden()
    assert "Gastos acima do salário em R$ 200,00" in page.warning_label.text()

    page.consider_debtors_check.setChecked(True)  # same data, still over
    assert not page.warning_label.isHidden()


def test_salary_without_spending_shows_chart_not_empty_message(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)

    page = ReportsPage(session_factory=session_factory)

    assert page.empty_label.isHidden()
    assert not page.chart.isHidden()
    assert _legend(page) == [(SALARY_LABEL, "R$ 1.000,00", "100,0%")]
