"""Report grouped by payment method: each slice opens a dropdown of categories."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import seed_person
from tests.ui.spending_support import seed_spending

from core.domain import Expense

from ui.dto import CategorySlice, PaymentMethodRef
from ui.legend_tree import flatten_legend
from ui.viewmodels.category_spending import SpendEntry
from ui.viewmodels.month_report import (
    SALARY_UNUSED_LABEL,
    MonthReportViewModel,
    ReportGrouping,
)
from ui.viewmodels.payment_method_spending import (
    PaymentGroup,
    totals_by_payment_and_category,
)
from ui.viewmodels.references import ReferenceDataViewModel

YEAR, MONTH = 2036, 3

_METHODS = [
    PaymentMethodRef(1, "Pix", "pix"),
    PaymentMethodRef(2, "Nubank", "card"),
]


def _entry(method_id: int, category_id: int, amount: int, modality: str | None = None) -> SpendEntry:
    expense = Expense(
        name="x",
        total_amount=amount,
        ref_month=MONTH,
        ref_year=YEAR,
        person_id=1,
        category_id=category_id,
        payment_method_id=method_id,
        total_installments=1,
        modality=modality,  # type: ignore[arg-type]
    )
    return SpendEntry(expense, amount)


def _slices(session_factory: sessionmaker[Session]) -> list[CategorySlice]:
    session = session_factory()
    try:
        reference = ReferenceDataViewModel(session)
        names = {ref.id: ref.name for ref in reference.categories()}
        view_model = MonthReportViewModel(
            session, names, payment_methods=reference.payment_methods()
        )
        return view_model.report_for_period(
            YEAR, MONTH, False, ReportGrouping.PAYMENT_METHOD
        ).slices
    finally:
        session.close()


def _spend(
    session_factory: sessionmaker[Session], category: str, amount: int, **kwargs: object
) -> None:
    seed_spending(
        session_factory,
        category=category,
        amount=amount,
        ref_month=MONTH,
        ref_year=YEAR,
        **kwargs,  # type: ignore[arg-type]
    )


def test_totals_sum_per_method_and_category() -> None:
    entries = [_entry(1, 10, 1_000), _entry(1, 10, 500), _entry(1, 11, 200)]

    totals = totals_by_payment_and_category(entries, _METHODS)

    assert totals == {PaymentGroup(1, None): {10: 1_500, 11: 200}}


def test_totals_keep_card_credit_and_debit_apart() -> None:
    entries = [_entry(2, 10, 800, "credit"), _entry(2, 10, 300, "debit")]

    totals = totals_by_payment_and_category(entries, _METHODS)

    assert totals == {
        PaymentGroup(2, "credit"): {10: 800},
        PaymentGroup(2, "debit"): {10: 300},
    }


def test_totals_of_no_entries_is_empty() -> None:
    assert totals_by_payment_and_category([], _METHODS) == {}


def test_method_slice_lists_its_categories_largest_first(
    session_factory: sessionmaker[Session],
) -> None:
    _spend(session_factory, "Mercado", 3_000)
    _spend(session_factory, "Lazer", 7_000)

    pix = _slices(session_factory)[0]

    assert [(g.label, g.amount_cents) for g in pix.groups] == [
        ("Lazer", 7_000),
        ("Mercado", 3_000),
    ]


def test_equal_categories_are_ordered_by_name(
    session_factory: sessionmaker[Session],
) -> None:
    _spend(session_factory, "Mercado", 1_000)
    _spend(session_factory, "Lazer", 1_000)

    pix = _slices(session_factory)[0]

    assert [g.label for g in pix.groups] == ["Lazer", "Mercado"]


def test_category_percent_is_of_its_own_method_total(
    session_factory: sessionmaker[Session],
) -> None:
    _spend(session_factory, "Mercado", 1_000)
    _spend(session_factory, "Lazer", 3_000)
    _spend(session_factory, "Mercado", 6_000, method=("Dinheiro", "cash"))

    by_label = {s.category_label: s for s in _slices(session_factory)}

    assert [g.percent_display for g in by_label["Pix"].groups] == ["75,0%", "25,0%"]
    assert [g.percent_display for g in by_label["Dinheiro"].groups] == ["100,0%"]


def test_category_percents_sum_to_one_hundred_per_method(
    session_factory: sessionmaker[Session],
) -> None:
    for category in ("Mercado", "Lazer", "Casa"):
        _spend(session_factory, category, 1_000)

    pix = _slices(session_factory)[0]

    tenths = [int(g.percent_display.rstrip("%").replace(",", "")) for g in pix.groups]
    assert sum(tenths) == 1000


def test_category_rows_show_amount_in_pt_br_and_have_no_subgroups(
    session_factory: sessionmaker[Session],
) -> None:
    _spend(session_factory, "Mercado", 123_456)

    group = _slices(session_factory)[0].groups[0]

    assert group.amount_display == "R$ 1.234,56"
    assert group.subgroups == ()


def test_card_credit_and_debit_slices_have_their_own_categories(
    session_factory: sessionmaker[Session],
) -> None:
    card = ("Nubank", "card")
    _spend(session_factory, "Mercado", 8_000, method=card, modality="credit")
    _spend(session_factory, "Lazer", 3_000, method=card, modality="debit")

    by_label = {s.category_label: s for s in _slices(session_factory)}

    assert [g.label for g in by_label["Nubank (crédito)"].groups] == ["Mercado"]
    assert [g.label for g in by_label["Nubank (débito)"].groups] == ["Lazer"]


def test_groups_add_up_to_the_slice_total(session_factory: sessionmaker[Session]) -> None:
    _spend(session_factory, "Mercado", 3_333)
    _spend(session_factory, "Lazer", 1_111)

    pix = _slices(session_factory)[0]

    assert sum(g.amount_cents for g in pix.groups) == pix.amount_cents


def test_unused_slices_have_no_dropdown(session_factory: sessionmaker[Session]) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    _spend(session_factory, "Mercado", 10_000)

    by_label = {s.category_label: s for s in _slices(session_factory)}

    assert by_label[SALARY_UNUSED_LABEL].groups == ()


def test_legend_opens_a_method_into_its_categories(
    session_factory: sessionmaker[Session],
) -> None:
    _spend(session_factory, "Mercado", 3_000)
    _spend(session_factory, "Lazer", 7_000)
    slices = _slices(session_factory)

    closed = flatten_legend(slices, set())
    opened = flatten_legend(slices, {("cat", "Pix")})

    assert [r.label for r in closed] == ["▸ Pix"]
    assert [r.label for r in opened] == ["▾ Pix", "      Lazer", "      Mercado"]
