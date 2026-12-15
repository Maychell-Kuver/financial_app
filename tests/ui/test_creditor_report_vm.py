"""CreditorReportViewModel: what the user still owes, grouped by creditor.

Every month is included unless a (year, month) competence filter is given.
Only installments with an open balance count; a creditor without any open
installment is omitted.
"""

from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.creditor_support import seed_debt
from ui.unit_of_work import unit_of_work
from ui.viewmodels.creditor_report import CreditorReportViewModel

SessionFactory = sessionmaker[Session]


def _report(session_factory: SessionFactory, **filters: int):
    with unit_of_work(session_factory) as session:
        return CreditorReportViewModel(session).report(**filters)


def test_groups_open_installments_by_creditor_across_all_months(
    session_factory: SessionFactory,
) -> None:
    seed_debt(session_factory, creditor="Matheus", months=(1, 2, 3), amount=30_000)
    seed_debt(session_factory, creditor="Ana", name="Curso", months=(6,), amount=10_000)

    report = _report(session_factory)

    assert [(r.name, r.open_cents, r.open_count) for r in report.rows] == [
        ("Matheus", 90_000, 3),
        ("Ana", 10_000, 1),
    ]
    assert report.total_open_cents == 100_000


def test_row_carries_payment_info_next_due_and_display(
    session_factory: SessionFactory,
) -> None:
    seed_debt(session_factory, payment_info="Pix para CPF: 123", months=(2, 3))

    [row] = _report(session_factory).rows

    assert row.payment_info == "Pix para CPF: 123"
    assert row.next_due == date(2037, 2, 11)
    assert row.open_display == "R$ 600,00"


def test_paid_installments_are_left_out_and_partial_counts_the_balance(
    session_factory: SessionFactory,
) -> None:
    ids = seed_debt(session_factory, months=(1, 2, 3), paid_numbers=(1,))
    from core.domain import Payment
    from db.repositories import PaymentRepository

    with unit_of_work(session_factory) as session:
        PaymentRepository(session).add(
            Payment(installment_id=ids[1], date=date(2037, 2, 1), amount=10_000)
        )

    [row] = _report(session_factory).rows

    assert row.open_count == 2
    assert row.open_cents == 20_000 + 30_000
    assert [i.installment_id for i in row.installments] == [ids[1], ids[2]]
    assert row.installments[0].open_cents == 20_000
    assert row.next_due == date(2037, 2, 11)


def test_installment_rows_are_labelled_name_number_of_total_and_sorted_by_due(
    session_factory: SessionFactory,
) -> None:
    seed_debt(session_factory, name="Moto", months=(1, 2, 3))

    [row] = _report(session_factory).rows

    assert [i.label for i in row.installments] == ["Moto 1/3", "Moto 2/3", "Moto 3/3"]
    assert [i.due_date for i in row.installments] == [
        date(2037, 1, 11), date(2037, 2, 11), date(2037, 3, 11),
    ]


def test_fully_paid_creditor_is_omitted(session_factory: SessionFactory) -> None:
    seed_debt(session_factory, creditor="Matheus", months=(1,), paid_numbers=(1,))
    seed_debt(session_factory, creditor="Ana", name="Curso", months=(1,))

    report = _report(session_factory)

    assert [r.name for r in report.rows] == ["Ana"]


def test_month_filter_uses_the_competence_month(session_factory: SessionFactory) -> None:
    seed_debt(session_factory, months=(1, 2, 3))

    report = _report(session_factory, year=2037, month=2)

    [row] = report.rows
    assert row.open_count == 1 and row.open_cents == 30_000


def test_month_filter_without_matches_is_empty(session_factory: SessionFactory) -> None:
    seed_debt(session_factory, months=(1, 2, 3))

    report = _report(session_factory, year=2037, month=9)

    assert report.rows == [] and report.total_open_cents == 0


def test_no_debts_gives_an_empty_report(session_factory: SessionFactory) -> None:
    report = _report(session_factory)

    assert report.rows == [] and report.total_open_cents == 0


def test_filter_needs_both_year_and_month(session_factory: SessionFactory) -> None:
    with pytest.raises(ValueError, match="month"):
        _report(session_factory, year=2037)
