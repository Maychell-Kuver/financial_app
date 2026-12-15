"""DebtorReportViewModel: the expenses listed under each debtor."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.debtor_report_support import pay_installment, seed_plan_installment
from tests.ui.spending_support import seed_spending

from ui.viewmodels.debtor_report import DebtorReport, DebtorRow, DebtorReportViewModel
from ui.viewmodels.references import ReferenceDataViewModel

YEAR, MONTH = 2041, 5


def _report(session_factory: sessionmaker[Session]) -> DebtorReport:
    session = session_factory()
    try:
        names = ReferenceDataViewModel(session).all_people_lookup()
        return DebtorReportViewModel(session, names).report_for_period(YEAR, MONTH)
    finally:
        session.close()


def _owe(session_factory: sessionmaker[Session], debtor: str, amount: int, name: str) -> None:
    seed_spending(
        session_factory,
        category="Mercado",
        amount=amount,
        ref_month=MONTH,
        ref_year=YEAR,
        debtor=debtor,
        name=name,
    )


def _row(report: DebtorReport, name: str) -> DebtorRow:
    return next(row for row in report.rows if row.debtor_name == name)


def test_each_debtor_lists_its_expenses_with_total_paid_and_open(
    session_factory: sessionmaker[Session],
) -> None:
    _owe(session_factory, "Bruno", 30_000, "b1")
    pay_installment(session_factory, year=YEAR, month=MONTH, expense_name="b1", amount=10_000)

    bruno = _row(_report(session_factory), "Bruno")

    assert [
        (e.label, e.total_display, e.paid_display, e.open_display) for e in bruno.expenses
    ] == [("b1", "R$ 300,00", "R$ 100,00", "R$ 200,00")]


def test_expenses_are_ordered_by_open_amount_then_name(
    session_factory: sessionmaker[Session],
) -> None:
    _owe(session_factory, "Bruno", 10_000, "b-small")
    _owe(session_factory, "Bruno", 20_000, "b-big")
    _owe(session_factory, "Bruno", 10_000, "a-small")

    bruno = _row(_report(session_factory), "Bruno")

    assert [e.label for e in bruno.expenses] == ["b-big", "a-small", "b-small"]


def test_a_fully_paid_expense_stays_listed_with_zero_open_and_goes_last(
    session_factory: sessionmaker[Session],
) -> None:
    _owe(session_factory, "Bruno", 5_000, "paid")
    _owe(session_factory, "Bruno", 1_000, "open")
    pay_installment(session_factory, year=YEAR, month=MONTH, expense_name="paid", amount=5_000)

    bruno = _row(_report(session_factory), "Bruno")

    assert [(e.label, e.open_display) for e in bruno.expenses] == [
        ("open", "R$ 10,00"),
        ("paid", "R$ 0,00"),
    ]


def test_an_overpayment_is_capped_at_the_installment_amount(
    session_factory: sessionmaker[Session],
) -> None:
    _owe(session_factory, "Bruno", 5_000, "b1")
    pay_installment(session_factory, year=YEAR, month=MONTH, expense_name="b1", amount=9_000)

    expense = _row(_report(session_factory), "Bruno").expenses[0]

    assert (expense.paid_cents, expense.open_cents) == (5_000, 0)


def test_the_expenses_add_up_to_the_debtor_row(
    session_factory: sessionmaker[Session],
) -> None:
    _owe(session_factory, "Bruno", 20_000, "b1")
    _owe(session_factory, "Bruno", 10_000, "b2")
    pay_installment(session_factory, year=YEAR, month=MONTH, expense_name="b1", amount=7_000)

    bruno = _row(_report(session_factory), "Bruno")

    assert sum(e.total_cents for e in bruno.expenses) == bruno.total_cents
    assert sum(e.paid_cents for e in bruno.expenses) == bruno.paid_cents
    assert sum(e.open_cents for e in bruno.expenses) == bruno.open_cents


def test_a_plan_expense_label_carries_the_installment_number(
    session_factory: sessionmaker[Session],
) -> None:
    seed_plan_installment(
        session_factory,
        debtor="Bruno",
        name="b3",
        number=2,
        of=3,
        amount=4_000,
        month=MONTH,
        year=YEAR,
    )

    bruno = _row(_report(session_factory), "Bruno")

    assert [e.label for e in bruno.expenses] == ["b3 2/3"]


def test_a_single_installment_expense_label_is_just_the_name(
    session_factory: sessionmaker[Session],
) -> None:
    _owe(session_factory, "Bruno", 1_000, "b1")

    assert _row(_report(session_factory), "Bruno").expenses[0].label == "b1"


def test_rows_carry_the_debtor_id_and_the_totals_row_has_no_expenses(
    session_factory: sessionmaker[Session],
) -> None:
    _owe(session_factory, "Bruno", 1_000, "b1")
    session = session_factory()
    try:
        people = {name: pid for pid, name in _people(session)}
    finally:
        session.close()

    report = _report(session_factory)

    assert _row(report, "Bruno").debtor_id == people["Bruno"]
    assert report.totals is not None and report.totals.expenses == ()


def test_build_without_extras_still_works() -> None:
    """Regression: the original three-argument ``DebtorRow.build`` is unchanged."""
    row = DebtorRow.build("Bruno", 30_000, 10_000)

    assert (row.open_display, row.debtor_id, row.expenses) == ("R$ 200,00", None, ())


def _people(session: Session) -> list[tuple[int, str]]:
    from db.repositories import PersonRepository

    return PersonRepository(session).list_with_ids()
