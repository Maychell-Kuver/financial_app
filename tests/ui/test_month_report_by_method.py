"""MonthReportViewModel grouped by payment method keeps the unused slices."""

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
from ui.widgets.chart_palette import SALARY_UNUSED_COLOR, VOUCHER_UNUSED_COLOR

YEAR, MONTH = 2035, 4

# Each Vale has its own unused slice, named after it (was one shared slice).
VOUCHER_UNUSED_LABEL = voucher_unused_label("Alelo")


def _report(
    session_factory: sessionmaker[Session],
    include_debtors: bool = False,
    grouping: ReportGrouping = ReportGrouping.PAYMENT_METHOD,
) -> MonthReport:
    session = session_factory()
    try:
        reference = ReferenceDataViewModel(session)
        names = {ref.id: ref.name for ref in reference.categories()}
        view_model = MonthReportViewModel(
            session, names, payment_methods=reference.payment_methods()
        )
        return view_model.report_for_period(YEAR, MONTH, include_debtors, grouping)
    finally:
        session.close()


def _amounts(report: MonthReport) -> dict[str, int]:
    return {s.category_label: s.amount_cents for s in report.slices}


def _spend(session_factory: sessionmaker[Session], amount: int, **kwargs: object) -> None:
    seed_spending(
        session_factory,
        category="Mercado",
        amount=amount,
        ref_month=MONTH,
        ref_year=YEAR,
        **kwargs,  # type: ignore[arg-type]
    )


def test_unused_salary_slice_follows_the_method_slices(
    session_factory: sessionmaker[Session],
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, 10_000)

    report = _report(session_factory)

    assert [s.category_label for s in report.slices] == ["Pix", SALARY_UNUSED_LABEL]
    assert _amounts(report)[SALARY_UNUSED_LABEL] == 90_000


def test_vale_spending_only_reduces_the_vale(session_factory: sessionmaker[Session]) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    owner = seed_person(session_factory, "Bia")
    seed_voucher(session_factory, "Alelo", owner, terms=((YEAR, 1, 80_000, 5),))
    _spend(session_factory, 10_000)
    _spend(session_factory, 5_000, method=("Alelo", "voucher"))

    amounts = _amounts(_report(session_factory))

    assert amounts["Pix"] == 10_000
    assert amounts["Alelo"] == 5_000
    assert amounts[SALARY_UNUSED_LABEL] == 90_000
    assert amounts[VOUCHER_UNUSED_LABEL] == 75_000


def test_debtor_switch_applies_to_unused_but_not_to_method_slices(
    session_factory: sessionmaker[Session],
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, 10_000)
    _spend(session_factory, 30_000, debtor="Bob")

    unchecked = _amounts(_report(session_factory, include_debtors=False))
    checked = _amounts(_report(session_factory, include_debtors=True))

    assert unchecked["Pix"] == checked["Pix"] == 40_000
    assert unchecked[SALARY_UNUSED_LABEL] == 90_000
    assert checked[SALARY_UNUSED_LABEL] == 60_000


def test_overspend_drops_the_slice_and_warns(session_factory: sessionmaker[Session]) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, 120_000)

    report = _report(session_factory)

    assert SALARY_UNUSED_LABEL not in _amounts(report)
    assert report.warnings == ["Gastos acima do salário em R$ 200,00"]


def test_unused_slices_use_the_fixed_blues(session_factory: sessionmaker[Session]) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    owner = seed_person(session_factory, "Bia")
    seed_voucher(session_factory, "Alelo", owner, terms=((YEAR, 1, 80_000, 5),))
    _spend(session_factory, 1_000)

    by_label = {s.category_label: s for s in _report(session_factory).slices}

    assert by_label[SALARY_UNUSED_LABEL].color_hex == SALARY_UNUSED_COLOR
    assert by_label[VOUCHER_UNUSED_LABEL].color_hex == VOUCHER_UNUSED_COLOR
    assert by_label["Pix"].color_hex is None


def test_percentages_sum_to_one_hundred_including_unused(
    session_factory: sessionmaker[Session],
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, 3_333)
    _spend(session_factory, 1_111, method=("Dinheiro", "cash"))

    report = _report(session_factory)

    total = sum(float(s.percent_display.rstrip("%").replace(",", ".")) for s in report.slices)
    assert round(total, 1) == 100.0


def test_default_grouping_is_still_category(session_factory: sessionmaker[Session]) -> None:
    """Regression: callers that pass no grouping keep getting category slices."""
    _spend(session_factory, 1_000)
    session = session_factory()
    try:
        names = {ref.id: ref.name for ref in ReferenceDataViewModel(session).categories()}
        default = MonthReportViewModel(session, names).report_for_period(YEAR, MONTH, False)
    finally:
        session.close()

    assert [s.category_label for s in default.slices] == ["Mercado"]
