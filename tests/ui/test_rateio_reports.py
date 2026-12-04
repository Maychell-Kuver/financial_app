"""Reports over a saved rateio (Airbnb 12x R$ 600,00: Maychell + Sueli).

"Quem deve" shows Sueli owing R$ 300,00 per month until she pays. The category
chart keeps the current rule: the owner's part counts in full and the debtor's
part only counts its open amount.
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Payment

from db.repositories import PaymentRepository

from tests.ui.rateio_support import (
    expenses_of,
    installments_of,
    rateio_draft,
    save_rateio,
    seed_rateio_refs,
)
from ui.unit_of_work import unit_of_work
from ui.viewmodels.debtor_report import DebtorReport, DebtorReportViewModel
from ui.viewmodels.month_report import MonthReportViewModel
from ui.viewmodels.references import ReferenceDataViewModel

SessionFactory = sessionmaker[Session]


def _airbnb(session_factory: SessionFactory) -> dict[str, int]:
    refs = seed_rateio_refs(session_factory)
    draft = rateio_draft(
        refs,
        debtors=["sueli"],
        name="Airbnb",
        total=60_000 * 12,
        installments=12,
        method="boleto",
        value_type="installment",
    )
    save_rateio(session_factory, draft)
    return refs


def _debtor_report(session_factory: SessionFactory, year: int, month: int) -> DebtorReport:
    session = session_factory()
    try:
        names = ReferenceDataViewModel(session).all_people_lookup()
        return DebtorReportViewModel(session, names).report_for_period(year, month)
    finally:
        session.close()


def _category_amounts(session_factory: SessionFactory, year: int, month: int) -> dict[str, int]:
    session = session_factory()
    try:
        reference = ReferenceDataViewModel(session)
        names = {ref.id: ref.name for ref in reference.categories()}
        view_model = MonthReportViewModel(
            session, names, payment_methods=reference.payment_methods()
        )
        report = view_model.report_for_period(year, month, False)
        return {s.category_label: s.amount_cents for s in report.slices}
    finally:
        session.close()


def _pay_sueli_first_installment(session_factory: SessionFactory, refs: dict[str, int]) -> None:
    sueli_part = next(
        e for e in expenses_of(session_factory) if e.debtor_id == refs["sueli"]
    )
    first = installments_of(session_factory, sueli_part.id)[0]
    with unit_of_work(session_factory) as session:
        PaymentRepository(session).add(
            Payment(installment_id=first.id, date=date(2026, 12, 11), amount=30_000)
        )


def test_sueli_owes_300_every_month_of_the_plan(session_factory: SessionFactory) -> None:
    _airbnb(session_factory)

    for year, month in ((2026, 12), (2027, 1), (2027, 11)):
        rows = _debtor_report(session_factory, year, month).rows
        assert [(r.debtor_name, r.open_cents) for r in rows] == [("Sueli", 30_000)]


def test_paying_the_installment_clears_the_month_but_not_the_next(
    session_factory: SessionFactory,
) -> None:
    refs = _airbnb(session_factory)

    _pay_sueli_first_installment(session_factory, refs)

    assert _debtor_report(session_factory, 2026, 12).rows[0].open_cents == 0
    assert _debtor_report(session_factory, 2027, 1).rows[0].open_cents == 30_000


def test_category_counts_owner_in_full_and_debtor_by_the_open_amount(
    session_factory: SessionFactory,
) -> None:
    refs = _airbnb(session_factory)

    assert _category_amounts(session_factory, 2026, 12) == {"Casa": 60_000}

    _pay_sueli_first_installment(session_factory, refs)

    assert _category_amounts(session_factory, 2026, 12) == {"Casa": 30_000}
