"""DebtorReportViewModel: per-debtor total / paid / open for a competence month."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.debtor_report_support import pay_installment
from tests.ui.spending_support import seed_spending

from ui.viewmodels.debtor_report import DebtorReport, DebtorReportViewModel
from ui.viewmodels.references import ReferenceDataViewModel

YEAR, MONTH = 2036, 5


def _report(session_factory: sessionmaker[Session], month: int = MONTH) -> DebtorReport:
    session = session_factory()
    try:
        names = ReferenceDataViewModel(session).all_people_lookup()
        return DebtorReportViewModel(session, names).report_for_period(YEAR, month)
    finally:
        session.close()


def _owe(
    session_factory: sessionmaker[Session],
    debtor: str | None,
    amount: int,
    name: str,
    month: int = MONTH,
) -> None:
    seed_spending(
        session_factory,
        category="Mercado",
        amount=amount,
        ref_month=month,
        ref_year=YEAR,
        debtor=debtor,
        name=name,
    )


def _by_name(report: DebtorReport) -> dict[str, tuple[int, int, int]]:
    return {r.debtor_name: (r.total_cents, r.paid_cents, r.open_cents) for r in report.rows}


def test_sums_each_debtor_total_paid_and_open(session_factory: sessionmaker[Session]) -> None:
    _owe(session_factory, "Bruno", 20_000, "b1")
    _owe(session_factory, "Bruno", 10_000, "b2")
    _owe(session_factory, "Carla", 5_000, "c1")
    pay_installment(session_factory, year=YEAR, month=MONTH, expense_name="b1", amount=10_000)

    report = _report(session_factory)

    assert _by_name(report) == {
        "Bruno": (30_000, 10_000, 20_000),
        "Carla": (5_000, 0, 5_000),
    }


def test_partial_payments_accumulate(session_factory: sessionmaker[Session]) -> None:
    _owe(session_factory, "Bruno", 10_000, "b1")
    pay_installment(session_factory, year=YEAR, month=MONTH, expense_name="b1", amount=2_500)
    pay_installment(session_factory, year=YEAR, month=MONTH, expense_name="b1", amount=1_500)

    assert _by_name(_report(session_factory)) == {"Bruno": (10_000, 4_000, 6_000)}


def test_fully_paid_installment_has_nothing_open(session_factory: sessionmaker[Session]) -> None:
    _owe(session_factory, "Bruno", 10_000, "b1")
    pay_installment(session_factory, year=YEAR, month=MONTH, expense_name="b1", amount=10_000)

    assert _by_name(_report(session_factory)) == {"Bruno": (10_000, 10_000, 0)}


def test_overpayment_is_capped_at_the_installment_amount(
    session_factory: sessionmaker[Session],
) -> None:
    _owe(session_factory, "Bruno", 10_000, "b1")
    _owe(session_factory, "Bruno", 5_000, "b2")
    pay_installment(session_factory, year=YEAR, month=MONTH, expense_name="b1", amount=15_000)

    assert _by_name(_report(session_factory)) == {"Bruno": (15_000, 10_000, 5_000)}


def test_expenses_without_debtor_are_ignored(session_factory: sessionmaker[Session]) -> None:
    _owe(session_factory, None, 99_000, "own")
    _owe(session_factory, "Bruno", 1_000, "b1")

    assert _by_name(_report(session_factory)) == {"Bruno": (1_000, 0, 1_000)}


def test_month_without_debtors_returns_no_rows(session_factory: sessionmaker[Session]) -> None:
    _owe(session_factory, "Bruno", 1_000, "b1", month=MONTH)
    _owe(session_factory, None, 5_000, "own", month=6)

    report = _report(session_factory, month=6)

    assert report.rows == []
    assert report.totals is None


def test_only_the_selected_competence_month_counts(
    session_factory: sessionmaker[Session],
) -> None:
    _owe(session_factory, "Bruno", 1_000, "may", month=MONTH)
    _owe(session_factory, "Bruno", 7_000, "june", month=6)

    assert _by_name(_report(session_factory, month=6)) == {"Bruno": (7_000, 0, 7_000)}


def test_rows_are_ordered_by_largest_open_amount(
    session_factory: sessionmaker[Session],
) -> None:
    _owe(session_factory, "Ana", 5_000, "a1")
    _owe(session_factory, "Bruno", 9_000, "b1")
    _owe(session_factory, "Carla", 20_000, "c1")
    pay_installment(session_factory, year=YEAR, month=MONTH, expense_name="c1", amount=18_000)

    names = [r.debtor_name for r in _report(session_factory).rows]

    assert names == ["Bruno", "Ana", "Carla"]


def test_totals_row_sums_every_debtor(session_factory: sessionmaker[Session]) -> None:
    _owe(session_factory, "Bruno", 20_000, "b1")
    _owe(session_factory, "Carla", 5_000, "c1")
    pay_installment(session_factory, year=YEAR, month=MONTH, expense_name="b1", amount=8_000)

    totals = _report(session_factory).totals

    assert totals is not None
    assert totals.debtor_name == "Total"
    assert (totals.total_cents, totals.paid_cents, totals.open_cents) == (25_000, 8_000, 17_000)


def test_display_texts_are_formatted_in_reais(session_factory: sessionmaker[Session]) -> None:
    _owe(session_factory, "Bruno", 30_000, "b1")
    pay_installment(session_factory, year=YEAR, month=MONTH, expense_name="b1", amount=10_000)

    row = _report(session_factory).rows[0]

    assert (row.total_display, row.paid_display, row.open_display) == (
        "R$ 300,00",
        "R$ 100,00",
        "R$ 200,00",
    )


def test_unknown_person_id_is_labelled_sem_nome(session_factory: sessionmaker[Session]) -> None:
    _owe(session_factory, "Bruno", 1_000, "b1")
    session = session_factory()
    try:
        report = DebtorReportViewModel(session, {}).report_for_period(YEAR, MONTH)
    finally:
        session.close()

    assert [r.debtor_name for r in report.rows] == ["Sem nome"]
