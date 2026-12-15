"""MonthReportViewModel fills the group/subgroup breakdown of each category slice."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.breakdown_support import month_report, seed_casa

from ui.viewmodels.month_report import ReportGrouping


def _casa_slice(session_factory: sessionmaker[Session], **kwargs: object):
    report = month_report(session_factory, **kwargs)  # type: ignore[arg-type]
    return next(s for s in report.slices if s.category_label == "Casa")


def test_category_grouping_fills_groups_and_subgroups(
    session_factory: sessionmaker[Session],
) -> None:
    seed_casa(session_factory)

    casa = _casa_slice(session_factory)

    assert casa.amount_cents == 7_000
    assert [(g.label, g.amount_cents) for g in casa.groups] == [
        ("Besteira", 3_000),
        ("Dieta", 3_000),
        ("Sem itens detalhados", 1_000),
    ]
    diet = casa.groups[1]
    assert [(s.label, s.amount_cents) for s in diet.subgroups] == [
        ("Carne", 2_000),
        ("Carboidrato", 1_000),
    ]


def test_groups_always_add_up_to_the_category_total(
    session_factory: sessionmaker[Session],
) -> None:
    seed_casa(session_factory, installments=2)

    casa = _casa_slice(session_factory)

    assert sum(g.amount_cents for g in casa.groups) == casa.amount_cents


def test_only_the_month_installment_of_a_parceled_note_counts(
    session_factory: sessionmaker[Session],
) -> None:
    seed_casa(session_factory, simple_total=0, installments=2)

    casa = _casa_slice(session_factory)

    assert casa.amount_cents == 3_000
    assert {g.label: g.amount_cents for g in casa.groups} == {
        "Besteira": 1_500,
        "Dieta": 1_500,
    }


def test_a_category_without_items_has_no_groups(
    session_factory: sessionmaker[Session],
) -> None:
    seed_casa(session_factory)

    report = month_report(session_factory)

    assert all(s.groups == () for s in report.slices if s.category_label != "Casa")


# Contract change (payment-method dropdown): these slices used to have no groups.
# They now list their categories, but never item groups or subgroups.
def test_payment_method_grouping_stops_at_the_category_level(
    session_factory: sessionmaker[Session],
) -> None:
    seed_casa(session_factory)

    report = month_report(session_factory, ReportGrouping.PAYMENT_METHOD)

    groups = [g for s in report.slices for g in s.groups]
    assert groups and {g.label for g in groups} == {"Casa"}
    assert all(g.subgroups == () for g in groups)
