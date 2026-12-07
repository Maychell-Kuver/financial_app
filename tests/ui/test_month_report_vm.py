"""MonthReportViewModel: category slices plus the unused salary/Vale slices."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import seed_person
from tests.ui.spending_support import seed_spending
from tests.ui.voucher_support import seed_voucher

from ui.viewmodels.month_report import (
    SALARY_UNUSED_LABEL,
    MonthReport,
    MonthReportViewModel,
    voucher_unused_label,
)
from ui.viewmodels.references import ReferenceDataViewModel
from ui.widgets.chart_palette import SALARY_UNUSED_COLOR, VOUCHER_UNUSED_COLOR

YEAR, MONTH = 2033, 4

# Each Vale has its own unused slice, named after it (was one shared slice).
VOUCHER_UNUSED_LABEL = voucher_unused_label("Alelo")


def _report(
    session_factory: sessionmaker[Session], include_debtors: bool = False
) -> MonthReport:
    session = session_factory()
    try:
        names = {ref.id: ref.name for ref in ReferenceDataViewModel(session).categories()}
        return MonthReportViewModel(session, names).report_for_period(
            YEAR, MONTH, include_debtors
        )
    finally:
        session.close()


def _amounts(report: MonthReport) -> dict[str, int]:
    return {s.category_label: s.amount_cents for s in report.slices}


def _spend(session_factory: sessionmaker[Session], amount: int, **kwargs: object) -> None:
    seed_spending(
        session_factory,
        category=str(kwargs.pop("category", "Mercado")),
        amount=amount,
        ref_month=MONTH,
        ref_year=YEAR,
        **kwargs,  # type: ignore[arg-type]
    )


def _seed_vale(session_factory: sessionmaker[Session], amount: int) -> None:
    owner = seed_person(session_factory, "Alice", gross_salary=0)
    seed_voucher(session_factory, "Alelo", owner, terms=((YEAR, 1, amount, 5),))


def test_salary_unused_example_from_the_request(session_factory: sessionmaker[Session]) -> None:
    """Net R$ 1.000 and a R$ 100 bill leave R$ 900 of the salary unused."""
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, 10_000)

    report = _report(session_factory)

    assert [s.category_label for s in report.slices] == ["Mercado", SALARY_UNUSED_LABEL]
    assert _amounts(report)[SALARY_UNUSED_LABEL] == 90_000
    assert report.slices[-1].amount_display == "R$ 900,00"


def test_salary_uses_net_after_deductions(session_factory: sessionmaker[Session]) -> None:
    seed_person(session_factory, "Alice", gross_salary=150_000, salary_deductions=50_000)

    report = _report(session_factory)

    assert _amounts(report) == {SALARY_UNUSED_LABEL: 100_000}


def test_vale_spending_only_reduces_the_vale(session_factory: sessionmaker[Session]) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    owner = seed_person(session_factory, "Bia")
    seed_voucher(session_factory, "Alelo", owner, terms=((YEAR, 1, 80_000, 5),))
    _spend(session_factory, 10_000)
    _spend(session_factory, 5_000, method=("Alelo", "voucher"))

    amounts = _amounts(_report(session_factory))

    assert amounts["Mercado"] == 15_000  # categories show every bill
    assert amounts[SALARY_UNUSED_LABEL] == 90_000
    assert amounts[VOUCHER_UNUSED_LABEL] == 75_000


def test_debtor_bills_do_not_reduce_unused_when_unchecked(
    session_factory: sessionmaker[Session],
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, 10_000)
    _spend(session_factory, 30_000, debtor="Bob")

    amounts = _amounts(_report(session_factory, include_debtors=False))

    assert amounts[SALARY_UNUSED_LABEL] == 90_000
    assert amounts["Mercado"] == 40_000


def test_debtor_bills_reduce_unused_when_checked(
    session_factory: sessionmaker[Session],
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, 10_000)
    _spend(session_factory, 30_000, debtor="Bob")

    amounts = _amounts(_report(session_factory, include_debtors=True))

    assert amounts[SALARY_UNUSED_LABEL] == 60_000
    assert amounts["Mercado"] == 40_000


def test_debtor_vale_bills_follow_the_same_switch(
    session_factory: sessionmaker[Session],
) -> None:
    owner = seed_person(session_factory, "Alice")
    seed_voucher(session_factory, "Alelo", owner, terms=((YEAR, 1, 80_000, 5),))
    _spend(session_factory, 20_000, debtor="Bob", method=("Alelo", "voucher"))

    unchecked = _amounts(_report(session_factory, include_debtors=False))
    checked = _amounts(_report(session_factory, include_debtors=True))

    assert unchecked[VOUCHER_UNUSED_LABEL] == 80_000
    assert checked[VOUCHER_UNUSED_LABEL] == 60_000


def test_salary_overspend_removes_slice_and_warns(
    session_factory: sessionmaker[Session],
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, 120_000)

    report = _report(session_factory)

    assert SALARY_UNUSED_LABEL not in _amounts(report)
    assert report.warnings == ["Gastos acima do salário em R$ 200,00"]


def test_vale_overspend_removes_slice_and_warns(
    session_factory: sessionmaker[Session],
) -> None:
    _seed_vale(session_factory, 10_000)
    _spend(session_factory, 15_000, method=("Alelo", "voucher"))

    report = _report(session_factory)

    assert VOUCHER_UNUSED_LABEL not in _amounts(report)
    assert report.warnings == ["Gastos acima do vale Alelo em R$ 50,00"]


def test_no_warnings_when_within_budget(session_factory: sessionmaker[Session]) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, 10_000)

    assert _report(session_factory).warnings == []


def test_unused_slices_come_last_salary_then_vale(
    session_factory: sessionmaker[Session],
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    owner = seed_person(session_factory, "Bia")
    seed_voucher(session_factory, "Alelo", owner, terms=((YEAR, 1, 80_000, 5),))
    _spend(session_factory, 1_000, category="Lazer")
    _spend(session_factory, 2_000, category="Saúde")

    labels = [s.category_label for s in _report(session_factory).slices]

    assert labels == ["Saúde", "Lazer", SALARY_UNUSED_LABEL, VOUCHER_UNUSED_LABEL]


def test_percentages_sum_to_one_hundred_including_unused(
    session_factory: sessionmaker[Session],
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    owner = seed_person(session_factory, "Bia")
    seed_voucher(session_factory, "Alelo", owner, terms=((YEAR, 1, 77_777, 5),))
    _spend(session_factory, 3_333)
    _spend(session_factory, 1_111, category="Lazer")

    report = _report(session_factory)

    total = sum(float(s.percent_display.rstrip("%").replace(",", ".")) for s in report.slices)
    assert round(total, 1) == 100.0


def test_unused_slices_use_the_fixed_blues(session_factory: sessionmaker[Session]) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    owner = seed_person(session_factory, "Bia")
    seed_voucher(session_factory, "Alelo", owner, terms=((YEAR, 1, 80_000, 5),))
    _spend(session_factory, 1_000)

    by_label = {s.category_label: s for s in _report(session_factory).slices}

    assert by_label[SALARY_UNUSED_LABEL].color_hex == SALARY_UNUSED_COLOR
    assert by_label[VOUCHER_UNUSED_LABEL].color_hex == VOUCHER_UNUSED_COLOR
    assert by_label["Mercado"].color_hex is None


def test_without_salary_or_vale_only_categories_appear(
    session_factory: sessionmaker[Session],
) -> None:
    _spend(session_factory, 1_000)

    assert [s.category_label for s in _report(session_factory).slices] == ["Mercado"]


def test_vale_not_started_yet_has_no_slice(session_factory: sessionmaker[Session]) -> None:
    owner = seed_person(session_factory, "Alice")
    seed_voucher(session_factory, "Alelo", owner, terms=((YEAR + 1, 1, 80_000, 5),))

    assert _report(session_factory).slices == []


def test_salary_alone_is_one_hundred_percent(session_factory: sessionmaker[Session]) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)

    report = _report(session_factory)

    assert [(s.category_label, s.percent_display) for s in report.slices] == [
        (SALARY_UNUSED_LABEL, "100,0%")
    ]
