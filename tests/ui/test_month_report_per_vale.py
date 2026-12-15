"""MonthReportViewModel: one unused slice (and one overspend warning) per Vale."""

import pytest
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import seed_person
from tests.ui.spending_support import seed_spending
from tests.ui.voucher_support import seed_voucher

from ui.viewmodels.month_report import (
    SALARY_UNUSED_LABEL,
    MonthReport,
    MonthReportViewModel,
    ReportGrouping,
    voucher_unused_label,
)
from ui.viewmodels.references import ReferenceDataViewModel
from ui.widgets.chart_palette import VOUCHER_UNUSED_COLOR

YEAR, MONTH = 2034, 4
ALELO_UNUSED = "Parte do vale Alelo não usada"
SODEXO_UNUSED = "Parte do vale Sodexo não usada"


def _report(
    session_factory: sessionmaker[Session],
    grouping: ReportGrouping = ReportGrouping.CATEGORY,
) -> MonthReport:
    session = session_factory()
    try:
        reference = ReferenceDataViewModel(session)
        names = {ref.id: ref.name for ref in reference.categories()}
        view_model = MonthReportViewModel(
            session, names, payment_methods=reference.payment_methods()
        )
        return view_model.report_for_period(YEAR, MONTH, False, grouping)
    finally:
        session.close()


def _amounts(report: MonthReport) -> dict[str, int]:
    return {s.category_label: s.amount_cents for s in report.slices}


def _spend(session_factory: sessionmaker[Session], amount: int, vale: str) -> None:
    seed_spending(
        session_factory,
        category="Mercado",
        amount=amount,
        ref_month=MONTH,
        ref_year=YEAR,
        method=(vale, "voucher"),
    )


def _seed_two_vales(
    session_factory: sessionmaker[Session], alelo: int = 80_000, sodexo: int = 30_000
) -> None:
    owner = seed_person(session_factory, "Bia", gross_salary=0)
    seed_voucher(session_factory, "Alelo", owner, terms=((YEAR, 1, alelo, 5),))
    seed_voucher(session_factory, "Sodexo", owner, terms=((YEAR, 1, sodexo, 5),))


def test_label_names_the_vale() -> None:
    assert voucher_unused_label("Alelo") == ALELO_UNUSED


def test_two_vales_give_two_slices(session_factory: sessionmaker[Session]) -> None:
    _seed_two_vales(session_factory)

    assert _amounts(_report(session_factory)) == {ALELO_UNUSED: 80_000, SODEXO_UNUSED: 30_000}


def test_spending_on_one_vale_does_not_reduce_the_other(
    session_factory: sessionmaker[Session],
) -> None:
    _seed_two_vales(session_factory)
    _spend(session_factory, 5_000, "Alelo")

    amounts = _amounts(_report(session_factory))

    assert amounts[ALELO_UNUSED] == 75_000
    assert amounts[SODEXO_UNUSED] == 30_000


def test_every_vale_slice_uses_the_same_dark_blue(
    session_factory: sessionmaker[Session],
) -> None:
    _seed_two_vales(session_factory)

    colors = {s.category_label: s.color_hex for s in _report(session_factory).slices}

    assert colors == {ALELO_UNUSED: VOUCHER_UNUSED_COLOR, SODEXO_UNUSED: VOUCHER_UNUSED_COLOR}


def test_overspent_vale_alone_warns_and_loses_its_slice(
    session_factory: sessionmaker[Session],
) -> None:
    _seed_two_vales(session_factory, alelo=10_000)
    _spend(session_factory, 15_000, "Alelo")

    report = _report(session_factory)

    assert ALELO_UNUSED not in _amounts(report)
    assert _amounts(report)[SODEXO_UNUSED] == 30_000
    assert report.warnings == ["Gastos acima do vale Alelo em R$ 50,00"]


def test_vale_without_recharge_in_force_has_no_slice_nor_warning(
    session_factory: sessionmaker[Session],
) -> None:
    owner = seed_person(session_factory, "Bia", gross_salary=0)
    seed_voucher(session_factory, "Alelo", owner, terms=((YEAR, 1, 80_000, 5),))
    seed_voucher(session_factory, "Sodexo", owner, terms=((YEAR + 1, 1, 30_000, 5),))

    report = _report(session_factory)

    assert [s.category_label for s in report.slices] == [ALELO_UNUSED]
    assert report.warnings == []


# The creditor grouping has no salary/Vale slices by design, so only the
# spending groupings are listed (parametrization setup; assertions unchanged).
@pytest.mark.parametrize(
    "grouping", [ReportGrouping.CATEGORY, ReportGrouping.PAYMENT_METHOD]
)
def test_order_is_spending_salary_then_each_vale(
    session_factory: sessionmaker[Session], grouping: ReportGrouping
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _seed_two_vales(session_factory)
    _spend(session_factory, 1_000, "Alelo")

    labels = [s.category_label for s in _report(session_factory, grouping).slices]

    assert labels[1:] == [SALARY_UNUSED_LABEL, ALELO_UNUSED, SODEXO_UNUSED]
