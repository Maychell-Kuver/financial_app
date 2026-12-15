"""Shared setup for the category dropdown tests (test code only).

Scenario, competence December 2026, category "Casa":
a detailed purchase (Dieta > Carne R$ 20, Dieta > Carboidrato R$ 10,
Besteira > Chocolate R$ 30) plus a simple bill "Luz" of R$ 10 without items.
"""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.item_support import detailed_draft, sample_items, save_ok, seed_catalog
from tests.ui.rateio_support import rateio_draft, save_rateio, seed_rateio_refs

from ui.viewmodels.month_report import MonthReport, MonthReportViewModel, ReportGrouping
from ui.viewmodels.references import ReferenceDataViewModel

SessionFactory = sessionmaker[Session]
YEAR, MONTH = 2026, 12


def seed_casa(
    session_factory: SessionFactory, *, simple_total: int = 1_000, installments: int = 1
) -> dict[str, int]:
    """Seed the scenario; return the reference ids and the catalog ids merged."""
    refs = seed_rateio_refs(session_factory)
    catalog = seed_catalog(session_factory)
    draft = detailed_draft(refs, sample_items(catalog), total_installments=installments)
    save_ok(session_factory, draft)
    if simple_total:
        simple = rateio_draft(refs, debtors=[], name="Luz", total=simple_total)
        simple.split = False
        simple.split_debtor_ids = []
        save_rateio(session_factory, simple)
    return {**refs, **catalog}


def month_report(
    session_factory: SessionFactory,
    grouping: ReportGrouping = ReportGrouping.CATEGORY,
) -> MonthReport:
    """The December 2026 report, read the way ReportsPage reads it."""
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
