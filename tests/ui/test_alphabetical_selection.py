"""Every selection list shows its entries in alphabetical order.

Data is seeded out of order (id order differs from name order, with an accented
and a lowercase name) so only a real sort can pass. Lists with a fixed meaning
(Não/Sim, Crédito/Débito, ...) and the "Todos" entry keep their position.
"""

import unicodedata

from PySide6.QtWidgets import QComboBox
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    CategoryRepository,
    PaymentMethodRepository,
)
from tests.ui.card_support import seed_card
from tests.ui.person_support import seed_person
from tests.ui.voucher_support import seed_voucher
from ui.expense_filter import ExpenseFilter, FilterOptions
from ui.unit_of_work import unit_of_work
from ui.viewmodels.voucher_management import VoucherManagementViewModel
from ui.widgets.expense_filter_bar import ExpenseFilterBar
from ui.windows.cards_dialog import CardsDialog
from ui.windows.categories_dialog import CategoriesDialog
from ui.windows.expense_dialog import ExpenseDialog
from ui.windows.people_dialog import PeopleDialog
from ui.windows.voucher_form_dialog import VoucherFormDialog
from ui.windows.vouchers_dialog import VouchersDialog

SessionFactory = sessionmaker[Session]
UNORDERED_NAMES = ("Zeca", "bia", "Ágata", "Carlos")


def _expected(labels: list[str]) -> list[str]:
    """Independent reference order: no case, no accents."""

    def key(text: str) -> str:
        decomposed = unicodedata.normalize("NFKD", text.casefold())
        return "".join(c for c in decomposed if not unicodedata.combining(c))

    return sorted(labels, key=key)


def _labels(combo: QComboBox) -> list[str]:
    return [combo.itemText(i) for i in range(combo.count())]


def _column(table: object, column: int = 0) -> list[str]:
    return [table.item(row, column).text() for row in range(table.rowCount())]


def _seed_people(session_factory: SessionFactory) -> list[int]:
    """People who can both own expenses and be debtors, inserted out of order."""
    return [seed_person(session_factory, n, type="both") for n in UNORDERED_NAMES]


def _seed_expense_refs(session_factory: SessionFactory) -> None:
    _seed_people(session_factory)
    with unit_of_work(session_factory) as session:
        for name in ("Mercado", "lazer", "Água", "Casa"):
            CategoryRepository(session).add(name=name, requires_debtor=False)
        for name in ("Pix", "dinheiro", "Ágio", "Boleto"):
            PaymentMethodRepository(session).add(name=name, type="pix")


def _dialog(session_factory: SessionFactory) -> ExpenseDialog:
    _seed_expense_refs(session_factory)
    return ExpenseDialog(session_factory=session_factory)


def test_expense_dialog_person_combo_is_alphabetical(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _dialog(session_factory)
    labels = _labels(dialog.person_combo)

    assert len(labels) >= len(UNORDERED_NAMES)
    assert labels == _expected(labels)


def test_expense_dialog_debtor_combo_is_alphabetical(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _dialog(session_factory)
    labels = _labels(dialog.debtor_combo)

    assert len(labels) >= len(UNORDERED_NAMES)
    assert labels == _expected(labels)


def test_expense_dialog_category_combo_is_alphabetical(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _dialog(session_factory)
    labels = _labels(dialog.category_combo)

    assert len(labels) >= 4
    assert labels == _expected(labels)


def test_expense_dialog_payment_combo_is_alphabetical(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _dialog(session_factory)
    labels = _labels(dialog.payment_method_combo)

    assert len(labels) >= 4
    assert labels == _expected(labels)


def test_sorted_combo_still_maps_each_label_to_its_id(
    qt_app: object, session_factory: SessionFactory
) -> None:
    ids = _seed_people(session_factory)
    dialog = ExpenseDialog(session_factory=session_factory)
    by_name = dict(zip(UNORDERED_NAMES, ids, strict=True))

    index = dialog.person_combo.findText("Ágata")

    assert dialog.person_combo.itemData(index) == by_name["Ágata"]


def test_rateio_lists_owner_first_then_debtors_alphabetically(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _dialog(session_factory)
    owner = dialog.person_combo.currentText()

    names = [dialog.split_list.item(i).text() for i in range(dialog.split_list.count())]

    assert names[0] == owner
    assert names[1:] == _expected(names[1:])
    assert len(names) >= len(UNORDERED_NAMES)


def test_fixed_expense_combos_keep_their_meaningful_order(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _dialog(session_factory)

    assert _labels(dialog.recurring_combo) == ["Não", "Sim"]
    assert dialog.recurring_combo.currentData() is False
    assert _labels(dialog.modality_combo) == ["Crédito", "Débito"]
    assert _labels(dialog.value_type_combo) == ["Valor da parcela", "Valor total"]


def _voucher_dialog(session_factory: SessionFactory) -> VoucherFormDialog:
    _seed_people(session_factory)
    return VoucherFormDialog(VoucherManagementViewModel(session_factory), None)


def test_voucher_form_owner_combo_is_alphabetical(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _voucher_dialog(session_factory)
    labels = _labels(dialog.owner_combo)

    assert len(labels) >= len(UNORDERED_NAMES)
    assert labels == _expected(labels)


def test_voucher_form_keeps_inactive_owner_in_alphabetical_place(
    qt_app: object, session_factory: SessionFactory
) -> None:
    from ui.dto import VoucherRow

    _seed_people(session_factory)
    voucher = VoucherRow(1, 1, "Alelo", 999, "Bruno", None, None)

    dialog = VoucherFormDialog(VoucherManagementViewModel(session_factory), voucher)

    labels = _labels(dialog.owner_combo)
    assert "Bruno" in labels
    assert labels == _expected(labels)


def test_voucher_edit_mode_combo_keeps_its_order(
    qt_app: object, session_factory: SessionFactory
) -> None:
    from ui.dto import VoucherRow

    voucher = VoucherRow(1, 1, "Alelo", 1, "Ana", None, None)

    dialog = VoucherFormDialog(VoucherManagementViewModel(session_factory), voucher)

    assert _labels(dialog.mode_combo) == ["Corrigir vigência atual", "Nova a partir do mês"]


_OPTIONS = FilterOptions(
    payment_methods=("Nubank", "Pix"),
    categories=("Casa", "Mercado"),
    debtors=("Ana", "Zeca"),
    statuses=("Pago", "Pendente"),
)


def test_filter_value_missing_from_options_is_listed_alphabetically(
    qt_app: object,
) -> None:
    bar = ExpenseFilterBar()

    bar.set_options(_OPTIONS, ExpenseFilter(debtor="Maria"))

    assert _labels(bar.debtor_combo) == ["Todos", "Ana", "Maria", "Zeca"]
    assert bar.debtor_combo.currentText() == "Maria"


def test_filter_todos_stays_first_even_when_it_sorts_later(qt_app: object) -> None:
    bar = ExpenseFilterBar()
    options = FilterOptions(("Aaa",), ("Aaa",), ("Aaa",), ("Aaa",))

    bar.set_options(options, ExpenseFilter(category="Zzz"))

    assert _labels(bar.category_combo) == ["Todos", "Aaa", "Zzz"]


def test_cards_table_is_alphabetical_and_selection_matches_row(
    qt_app: object, session_factory: SessionFactory
) -> None:
    for nickname in ("Zeta", "alfa", "Ágata", "Beta"):
        seed_card(session_factory, nickname)
    dialog = CardsDialog(session_factory)

    assert _column(dialog.table) == _expected(_column(dialog.table))
    dialog.table.selectRow(0)
    assert dialog.selected_card().nickname == dialog.table.item(0, 0).text()
    assert dialog.table.item(0, 0).text() == "Ágata"


def test_people_table_is_alphabetical_and_selection_matches_row(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _seed_people(session_factory)
    dialog = PeopleDialog(session_factory)

    names = _column(dialog.table)
    assert names == _expected(names)
    dialog.table.selectRow(0)
    assert dialog.selected_person().name == names[0]


def test_categories_table_is_alphabetical_and_selection_matches_row(
    qt_app: object, session_factory: SessionFactory
) -> None:
    with unit_of_work(session_factory) as session:
        for name in ("Mercado", "lazer", "Água", "Casa"):
            CategoryRepository(session).add(name=name, requires_debtor=False)
    dialog = CategoriesDialog(session_factory)

    names = _column(dialog.table)
    assert names == _expected(names)
    dialog.table.selectRow(1)
    assert dialog.selected_category().name == names[1]


def test_vouchers_table_is_alphabetical_and_selection_matches_row(
    qt_app: object, session_factory: SessionFactory
) -> None:
    owner = _seed_people(session_factory)[0]
    for nickname in ("Zeta", "alfa", "Ágata", "Beta"):
        seed_voucher(session_factory, nickname, owner)
    dialog = VouchersDialog(session_factory)

    names = _column(dialog.table)
    assert names == _expected(names)
    dialog.table.selectRow(0)
    assert dialog.selected_voucher().nickname == names[0]
