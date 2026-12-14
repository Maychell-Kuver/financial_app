"""Debtor column of the main installments table (RED-first tests).

Rule: a ``debtor_id`` always shows the person's name (any category, inactive
people included); without one, a category that requires a debtor shows the
``—`` marker; otherwise the cell is empty.

Covers ``resolve_debtor_label``, ``map_installment_to_row``,
``InstallmentListViewModel.rows_for_period`` and the ``MainWindow`` table.
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Expense, Installment

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_list import (
    InstallmentListViewModel,
    RefLookup,
    map_installment_to_row,
    resolve_debtor_label,
)
from ui.windows.main_window import MainWindow

_MARKER = "—"
_EXPECTED_HEADERS = [
    "Nome",
    "Parcela",
    "Valor",
    "Vencimento",
    "Forma de pagamento",
    "Categoria",
    "Pessoa",
    "Status",
]
_DEBTOR_COLUMN = 6


def _expense(category_id: int, debtor_id: int | None) -> Expense:
    return Expense(
        name="Gasto",
        total_amount=10_000,
        ref_month=3,
        ref_year=2030,
        person_id=1,
        category_id=category_id,
        payment_method_id=1,
        total_installments=1,
        debtor_id=debtor_id,
    )


def _refs() -> RefLookup:
    """Category 7 requires a debtor; category 8 does not; person 5 is 'Bia'."""
    return RefLookup(
        payment_methods={1: "Pix"},
        categories={7: "Devem", 8: "Mercado"},
        people={5: "Bia"},
        debtor_required_category_ids=frozenset({7}),
    )


def test_label_is_debtor_name_when_debtor_present() -> None:
    assert resolve_debtor_label(_expense(7, 5), _refs()) == "Bia"


def test_label_is_debtor_name_even_for_plain_category() -> None:
    assert resolve_debtor_label(_expense(8, 5), _refs()) == "Bia"


def test_label_is_marker_when_required_category_has_no_debtor() -> None:
    assert resolve_debtor_label(_expense(7, None), _refs()) == _MARKER


def test_label_is_empty_for_plain_category_without_debtor() -> None:
    assert resolve_debtor_label(_expense(8, None), _refs()) == ""


def test_label_resolves_person_missing_from_lookup_to_empty_name() -> None:
    """An unknown id must not crash the listing; it falls back to the marker."""
    assert resolve_debtor_label(_expense(8, 99), _refs()) == _MARKER


def test_map_installment_to_row_carries_debtor_label() -> None:
    installment = Installment(
        expense_id=1, number=1, amount=10_000, due_date=date(2030, 3, 10)
    )
    row = map_installment_to_row(
        installment,
        _expense(7, 5),
        "Pix",
        "Devem",
        0,
        date(2030, 3, 1),
        debtor_label="Bia",
    )
    assert row.debtor_label == "Bia"


def test_map_installment_to_row_defaults_debtor_label_to_empty() -> None:
    installment = Installment(
        expense_id=1, number=1, amount=10_000, due_date=date(2030, 3, 10)
    )
    row = map_installment_to_row(
        installment, _expense(8, None), "Pix", "Mercado", 0, date(2030, 3, 1)
    )
    assert row.debtor_label == ""


def _seed_three_expenses(session: Session) -> RefLookup:
    """Seed: Devem+debtor, Devem without debtor, Mercado without debtor."""
    owner = PersonRepository(session).add(name="Ana")
    debtor = PersonRepository(session).add(name="Caio")
    categories = CategoryRepository(session)
    devem = categories.add(name="Devem", requires_debtor=True)
    mercado = categories.add(name="Mercado", requires_debtor=False)
    pix = PaymentMethodRepository(session).add(name="Pix", type="pix")
    for name, category_id, debtor_id in (
        ("A", devem, debtor),
        ("B", devem, None),
        ("C", mercado, None),
    ):
        expense = ExpenseRepository(session).add(
            Expense(
                name=name,
                total_amount=10_000,
                ref_month=3,
                ref_year=2030,
                person_id=owner,
                category_id=category_id,
                payment_method_id=pix,
                total_installments=1,
                debtor_id=debtor_id,
            )
        )
        InstallmentRepository(session).add(
            Installment(
                expense_id=expense.id,
                number=1,
                amount=10_000,
                due_date=date(2030, 3, 10),
            )
        )
    session.flush()
    return RefLookup(
        payment_methods={pix: "Pix"},
        categories={devem: "Devem", mercado: "Mercado"},
        people={owner: "Ana", debtor: "Caio"},
        debtor_required_category_ids=frozenset({devem}),
    )


def test_rows_for_period_fill_debtor_label_per_rule(session: Session) -> None:
    refs = _seed_three_expenses(session)

    rows = InstallmentListViewModel(session, refs).rows_for_period(2030, 3)

    assert {r.name: r.debtor_label for r in rows} == {
        "A": "Caio",
        "B": _MARKER,
        "C": "",
    }


def test_main_window_headers_have_debtor_between_category_and_status(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)
    headers = [
        window.table.horizontalHeaderItem(c).text()
        for c in range(window.table.columnCount())
    ]
    assert headers == _EXPECTED_HEADERS


def test_main_window_debtor_cells_follow_rule(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    with unit_of_work(session_factory) as session:
        _seed_three_expenses(session)
    window = MainWindow(session_factory=session_factory)
    window.selector.year_spin.setValue(2030)
    window.selector.set_month(3)

    cells = {
        window.table.item(r, 0).text(): window.table.item(r, _DEBTOR_COLUMN).text()
        for r in range(window.table.rowCount())
    }

    # Column is now "Pessoa": a plain expense without debtor shows its owner.
    assert cells == {"A": "Caio", "B": _MARKER, "C": "Ana"}
