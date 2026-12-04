"""Spending per payment method: card credit/debit split, labels, colors."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.spending_support import seed_spending

from ui.dto import CategorySlice, PaymentMethodRef
from ui.viewmodels.month_report import MonthReportViewModel, ReportGrouping
from ui.viewmodels.payment_method_spending import (
    PaymentGroup,
    payment_color_index,
    payment_group_label,
)
from ui.viewmodels.references import ReferenceDataViewModel

YEAR = 2034

_METHODS = [
    PaymentMethodRef(1, "Pix", "pix"),
    PaymentMethodRef(2, "Nubank", "card"),
    PaymentMethodRef(3, "Alelo", "voucher"),
]


def _slices(
    session_factory: sessionmaker[Session], month: int, include_debtors: bool = False
) -> list[CategorySlice]:
    """Run the report in a short read session, grouped by payment method."""
    session = session_factory()
    try:
        reference = ReferenceDataViewModel(session)
        names = {ref.id: ref.name for ref in reference.categories()}
        view_model = MonthReportViewModel(
            session, names, payment_methods=reference.payment_methods()
        )
        return view_model.report_for_period(
            YEAR, month, include_debtors, ReportGrouping.PAYMENT_METHOD
        ).slices
    finally:
        session.close()


def _spend(
    session_factory: sessionmaker[Session], month: int, amount: int, **kwargs: object
) -> None:
    seed_spending(
        session_factory,
        category="Mercado",
        amount=amount,
        ref_month=month,
        ref_year=YEAR,
        **kwargs,  # type: ignore[arg-type]
    )


def test_sums_installments_per_method(session_factory: sessionmaker[Session]) -> None:
    _spend(session_factory, 1, 10_000)
    _spend(session_factory, 1, 5_000)
    _spend(session_factory, 1, 2_500, method=("Dinheiro", "cash"))

    slices = _slices(session_factory, 1)

    assert [(s.category_label, s.amount_cents) for s in slices] == [
        ("Pix", 15_000),
        ("Dinheiro", 2_500),
    ]


def test_card_credit_and_debit_are_separate_slices(
    session_factory: sessionmaker[Session],
) -> None:
    card = ("Nubank", "card")
    _spend(session_factory, 2, 8_000, method=card, modality="credit")
    _spend(session_factory, 2, 3_000, method=card, modality="debit")
    _spend(session_factory, 2, 1_000)

    slices = _slices(session_factory, 2)

    assert [(s.category_label, s.amount_cents) for s in slices] == [
        ("Nubank (crédito)", 8_000),
        ("Nubank (débito)", 3_000),
        ("Pix", 1_000),
    ]


def test_same_card_and_modality_are_summed(session_factory: sessionmaker[Session]) -> None:
    card = ("Nubank", "card")
    _spend(session_factory, 3, 4_000, method=card, modality="credit")
    _spend(session_factory, 3, 6_000, method=card, modality="credit")

    slices = _slices(session_factory, 3)

    assert [(s.category_label, s.amount_cents) for s in slices] == [
        ("Nubank (crédito)", 10_000)
    ]


def test_non_card_methods_have_no_suffix_even_with_modality(
    session_factory: sessionmaker[Session],
) -> None:
    _spend(session_factory, 4, 5_000, method=("Alelo", "voucher"), modality="debit")
    _spend(session_factory, 4, 1_000, method=("Boleto", "boleto"))

    labels = [s.category_label for s in _slices(session_factory, 4)]

    assert labels == ["Alelo", "Boleto"]


def test_ignores_other_competence_months(session_factory: sessionmaker[Session]) -> None:
    _spend(session_factory, 5, 10_000)
    _spend(session_factory, 6, 9_999)

    assert [s.amount_cents for s in _slices(session_factory, 5)] == [10_000]


def test_includes_debtor_parts(session_factory: sessionmaker[Session]) -> None:
    _spend(session_factory, 7, 10_000)
    _spend(session_factory, 7, 7_000, debtor="Bob")

    assert [s.amount_cents for s in _slices(session_factory, 7)] == [17_000]


def test_orders_from_largest_to_smallest(session_factory: sessionmaker[Session]) -> None:
    _spend(session_factory, 8, 1_000, method=("Boleto", "boleto"))
    _spend(session_factory, 8, 9_000)
    _spend(session_factory, 8, 4_000, method=("Dinheiro", "cash"))

    labels = [s.category_label for s in _slices(session_factory, 8)]

    assert labels == ["Pix", "Dinheiro", "Boleto"]


def test_empty_month_returns_empty_list(session_factory: sessionmaker[Session]) -> None:
    assert _slices(session_factory, 9) == []


def test_amount_is_formatted_in_pt_br(session_factory: sessionmaker[Session]) -> None:
    _spend(session_factory, 10, 123_456)

    first = _slices(session_factory, 10)[0]

    assert first.amount_display == "R$ 1.234,56"
    assert first.percent_display == "100,0%"


def test_percentages_sum_to_one_hundred(session_factory: sessionmaker[Session]) -> None:
    for method in (("Pix", "pix"), ("Dinheiro", "cash"), ("Boleto", "boleto")):
        _spend(session_factory, 11, 1_000, method=method)

    slices = _slices(session_factory, 11)

    assert sorted(s.percent_display for s in slices) == ["33,3%", "33,3%", "33,4%"]


def test_color_index_is_stable_across_months_and_distinct_per_modality(
    session_factory: sessionmaker[Session],
) -> None:
    card = ("Nubank", "card")
    _spend(session_factory, 12, 9_000, method=card, modality="credit")
    _spend(session_factory, 12, 1_000, method=card, modality="debit")
    _spend(session_factory, 1, 1_000, method=card, modality="credit")
    _spend(session_factory, 1, 9_000, method=card, modality="debit")

    first = {s.category_label: s.color_index for s in _slices(session_factory, 12)}
    second = {s.category_label: s.color_index for s in _slices(session_factory, 1)}

    assert first == second
    assert first["Nubank (crédito)"] != first["Nubank (débito)"]


def test_label_adds_modality_only_for_cards() -> None:
    assert payment_group_label(PaymentGroup(2, "credit"), _METHODS) == "Nubank (crédito)"
    assert payment_group_label(PaymentGroup(2, "debit"), _METHODS) == "Nubank (débito)"
    assert payment_group_label(PaymentGroup(1, None), _METHODS) == "Pix"
    assert payment_group_label(PaymentGroup(3, "debit"), _METHODS) == "Alelo"


def test_label_of_unknown_method_is_a_placeholder() -> None:
    assert payment_group_label(PaymentGroup(999, None), _METHODS) == "Sem método"


def test_color_index_orders_by_method_id_then_modality() -> None:
    credit = payment_color_index(PaymentGroup(2, "credit"), _METHODS)
    debit = payment_color_index(PaymentGroup(2, "debit"), _METHODS)
    pix = payment_color_index(PaymentGroup(1, None), _METHODS)

    assert pix < credit < debit
