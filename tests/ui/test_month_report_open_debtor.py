"""MonthReportViewModel: debtor parts count only their open (unpaid) amount."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.debtor_report_support import pay_installment
from tests.ui.person_support import seed_person
from tests.ui.spending_support import seed_spending

from ui.viewmodels.month_report import (
    SALARY_UNUSED_LABEL,
    MonthReport,
    MonthReportViewModel,
    ReportGrouping,
)
from ui.viewmodels.references import ReferenceDataViewModel

YEAR, MONTH = 2038, 6


def _report(
    session_factory: sessionmaker[Session],
    include_debtors: bool = False,
    grouping: ReportGrouping = ReportGrouping.CATEGORY,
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


def _spend(
    session_factory: sessionmaker[Session],
    category: str,
    amount: int,
    name: str,
    debtor: str | None = None,
) -> None:
    seed_spending(
        session_factory,
        category=category,
        amount=amount,
        ref_month=MONTH,
        ref_year=YEAR,
        debtor=debtor,
        name=name,
    )


def _pay(session_factory: sessionmaker[Session], name: str, amount: int) -> None:
    pay_installment(
        session_factory, year=YEAR, month=MONTH, expense_name=name, amount=amount
    )


def test_partial_payment_shows_only_the_open_amount(
    session_factory: sessionmaker[Session],
) -> None:
    _spend(session_factory, "Devem", 36_120, "d1", debtor="Bruno")
    _pay(session_factory, "d1", 18_500)

    assert _amounts(_report(session_factory)) == {"Devem": 17_620}


def test_fully_paid_debtor_part_has_no_slice(session_factory: sessionmaker[Session]) -> None:
    _spend(session_factory, "Devem", 10_000, "d1", debtor="Bruno")
    _spend(session_factory, "Mercado", 3_000, "m1")
    _pay(session_factory, "d1", 10_000)

    assert _amounts(_report(session_factory)) == {"Mercado": 3_000}


def test_overpayment_is_capped_and_never_negative(
    session_factory: sessionmaker[Session],
) -> None:
    _spend(session_factory, "Devem", 10_000, "d1", debtor="Bruno")
    _spend(session_factory, "Mercado", 3_000, "m1")
    _pay(session_factory, "d1", 25_000)

    assert _amounts(_report(session_factory)) == {"Mercado": 3_000}


def test_own_expense_keeps_full_amount_even_with_a_payment(
    session_factory: sessionmaker[Session],
) -> None:
    _spend(session_factory, "Mercado", 8_000, "m1")
    _pay(session_factory, "m1", 8_000)

    assert _amounts(_report(session_factory)) == {"Mercado": 8_000}


def test_split_expense_in_another_category_uses_the_open_amount(
    session_factory: sessionmaker[Session],
) -> None:
    _spend(session_factory, "Lazer", 6_000, "own")
    _spend(session_factory, "Lazer", 4_000, "part", debtor="Bruno")
    _pay(session_factory, "part", 1_500)

    assert _amounts(_report(session_factory)) == {"Lazer": 8_500}


def test_payment_method_grouping_uses_the_open_amount(
    session_factory: sessionmaker[Session],
) -> None:
    _spend(session_factory, "Devem", 10_000, "d1", debtor="Bruno")
    _pay(session_factory, "d1", 4_000)

    report = _report(session_factory, grouping=ReportGrouping.PAYMENT_METHOD)

    assert sum(s.amount_cents for s in report.slices) == 6_000


def test_unused_salary_deducts_only_the_open_debtor_amount(
    session_factory: sessionmaker[Session],
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, "Devem", 10_000, "d1", debtor="Bruno")
    _pay(session_factory, "d1", 4_000)

    report = _report(session_factory, include_debtors=True)

    assert _amounts(report)[SALARY_UNUSED_LABEL] == 94_000


def test_everything_paid_leaves_no_slices(session_factory: sessionmaker[Session]) -> None:
    _spend(session_factory, "Devem", 10_000, "d1", debtor="Bruno")
    _pay(session_factory, "d1", 10_000)

    report = _report(session_factory)

    assert report.slices == []
