"""CategorySpendingViewModel: owner spending per category in a competence month."""

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import CategoryRepository

from ui.dto import CategorySlice
from ui.viewmodels.category_spending import CategorySpendingViewModel
from ui.viewmodels.references import ReferenceDataViewModel

from tests.ui.spending_support import seed_spending


def _slices(
    session_factory: sessionmaker[Session], year: int, month: int
) -> list[CategorySlice]:
    """Run the viewmodel in a short read session."""
    session = session_factory()
    try:
        names = {ref.id: ref.name for ref in ReferenceDataViewModel(session).categories()}
        return CategorySpendingViewModel(session, names).slices_for_period(year, month)
    finally:
        session.close()


def test_sums_installments_per_category(session_factory: sessionmaker[Session]) -> None:
    seed_spending(session_factory, category="Mercado", amount=10_000, ref_month=3, ref_year=2031)
    seed_spending(session_factory, category="Mercado", amount=5_000, ref_month=3, ref_year=2031)
    seed_spending(session_factory, category="Lazer", amount=2_500, ref_month=3, ref_year=2031)

    slices = _slices(session_factory, 2031, 3)

    assert [(s.category_label, s.amount_cents) for s in slices] == [
        ("Mercado", 15_000),
        ("Lazer", 2_500),
    ]


def test_ignores_other_competence_months(session_factory: sessionmaker[Session]) -> None:
    seed_spending(session_factory, category="Mercado", amount=10_000, ref_month=3, ref_year=2031)
    seed_spending(session_factory, category="Mercado", amount=9_999, ref_month=4, ref_year=2031)

    slices = _slices(session_factory, 2031, 3)

    assert [s.amount_cents for s in slices] == [10_000]


def test_includes_debtor_parts(session_factory: sessionmaker[Session]) -> None:
    """Every bill counts, including those owed by a debtor (user decision)."""
    seed_spending(session_factory, category="Mercado", amount=10_000, ref_month=3, ref_year=2031)
    seed_spending(
        session_factory, category="Mercado", amount=7_000, ref_month=3, ref_year=2031, debtor="Bob"
    )
    seed_spending(
        session_factory, category="Lazer", amount=4_000, ref_month=3, ref_year=2031, debtor="Bob"
    )

    slices = _slices(session_factory, 2031, 3)

    assert [(s.category_label, s.amount_cents) for s in slices] == [
        ("Mercado", 17_000),
        ("Lazer", 4_000),
    ]


def test_orders_from_largest_to_smallest(session_factory: sessionmaker[Session]) -> None:
    seed_spending(session_factory, category="Lazer", amount=1_000, ref_month=5, ref_year=2031)
    seed_spending(session_factory, category="Mercado", amount=9_000, ref_month=5, ref_year=2031)
    seed_spending(session_factory, category="Saúde", amount=4_000, ref_month=5, ref_year=2031)

    slices = _slices(session_factory, 2031, 5)

    assert [s.category_label for s in slices] == ["Mercado", "Saúde", "Lazer"]


def test_empty_month_returns_empty_list(session_factory: sessionmaker[Session]) -> None:
    assert _slices(session_factory, 2031, 6) == []


def test_amount_is_formatted_in_pt_br(session_factory: sessionmaker[Session]) -> None:
    seed_spending(session_factory, category="Mercado", amount=123_456, ref_month=7, ref_year=2031)

    slices = _slices(session_factory, 2031, 7)

    assert slices[0].amount_display == "R$ 1.234,56"
    assert slices[0].percent_display == "100,0%"


def test_percentages_sum_to_one_hundred(session_factory: sessionmaker[Session]) -> None:
    for category in ("Mercado", "Lazer", "Saúde"):
        seed_spending(session_factory, category=category, amount=1_000, ref_month=8, ref_year=2031)

    slices = _slices(session_factory, 2031, 8)

    total = sum(float(s.percent_display.rstrip("%").replace(",", ".")) for s in slices)
    assert round(total, 1) == 100.0
    assert sorted(s.percent_display for s in slices) == ["33,3%", "33,3%", "33,4%"]


def test_color_index_follows_category_order_not_amount(
    session_factory: sessionmaker[Session],
) -> None:
    """A category keeps its color index whichever month/amount ranking it has."""
    seed_spending(session_factory, category="Mercado", amount=1_000, ref_month=9, ref_year=2031)
    seed_spending(session_factory, category="Lazer", amount=9_000, ref_month=9, ref_year=2031)
    seed_spending(session_factory, category="Mercado", amount=9_000, ref_month=10, ref_year=2031)
    seed_spending(session_factory, category="Lazer", amount=1_000, ref_month=10, ref_year=2031)

    sept = {s.category_label: s.color_index for s in _slices(session_factory, 2031, 9)}
    octo = {s.category_label: s.color_index for s in _slices(session_factory, 2031, 10)}

    assert sept == octo
    assert sept["Mercado"] != sept["Lazer"]


def test_category_list_is_not_modified(session_factory: sessionmaker[Session]) -> None:
    """Reading spending never writes categories (sanity on the read path)."""
    seed_spending(session_factory, category="Mercado", amount=1_000, ref_month=11, ref_year=2031)
    session = session_factory()
    try:
        before = CategoryRepository(session).list_all()
    finally:
        session.close()

    _slices(session_factory, 2031, 11)

    session = session_factory()
    try:
        assert CategoryRepository(session).list_all() == before
    finally:
        session.close()
