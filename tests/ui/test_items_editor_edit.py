"""ItemsEditorDialog: editing an item already in the list ("Editar").

Selecting a row and clicking "Editar" (or double-clicking it) loads the item
into the form; "Salvar alteração" replaces it in place, keeping its position.
"""

from dataclasses import replace

import pytest
from sqlalchemy.orm import Session, sessionmaker

from core.domain import ExpenseItem

from tests.ui.item_support import sample_items, seed_catalog
from ui.viewmodels.item_catalog import ItemCatalogViewModel
from ui.windows.items_editor_dialog import ItemsEditorDialog

SessionFactory = sessionmaker[Session]
_ADD_TEXT = "Adicionar"
_SAVE_TEXT = "Salvar alteração"


@pytest.fixture
def catalog(session_factory: SessionFactory) -> dict[str, int]:
    return seed_catalog(session_factory)


def _stored_items(catalog: dict[str, int]) -> list[ExpenseItem]:
    """The sample items as loaded from a saved expense (ids filled)."""
    return [
        replace(item, id=100 + index, expense_id=7)
        for index, item in enumerate(sample_items(catalog))
    ]


def _dialog(session_factory: SessionFactory, catalog: dict[str, int]) -> ItemsEditorDialog:
    return ItemsEditorDialog(session_factory, _stored_items(catalog))


def _edit_row(dialog: ItemsEditorDialog, row: int) -> None:
    dialog.table.selectRow(row)
    dialog.edit_button.click()


def _row_texts(dialog: ItemsEditorDialog, row: int) -> list[str]:
    return [dialog.table.item(row, column).text() for column in range(5)]


def test_edit_loads_the_selected_item_into_the_form(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)

    _edit_row(dialog, 0)

    assert dialog.product_combo.currentText() == "Guisado de acém"
    assert dialog.quantity_edit.text() == "0,5"
    assert dialog.unit_combo.currentText() == "KG"
    assert dialog.amount_edit.text() == "20,00"
    assert dialog.group_combo.currentText() == "Dieta"
    assert dialog.subgroup_combo.currentText() == "Carne"


def test_edit_keeps_the_items_own_group_and_subgroup_not_the_products_default(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    items = _stored_items(catalog)
    items[2] = replace(items[2], group_id=catalog["diet"], subgroup_id=catalog["carb_sub"])
    dialog = ItemsEditorDialog(session_factory, items)

    _edit_row(dialog, 2)

    assert dialog.product_combo.currentText() == "Chocolate"
    assert dialog.group_combo.currentText() == "Dieta"
    assert dialog.subgroup_combo.currentText() == "Carboidrato"


def test_double_click_starts_the_edit_too(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)

    dialog.table.cellDoubleClicked.emit(1, 0)

    assert dialog.product_combo.currentText() == "Arroz"
    assert dialog.amount_edit.text() == "10,00"
    assert dialog.add_button.text() == _SAVE_TEXT


def test_edit_without_a_selected_row_does_nothing(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)

    dialog.edit_button.click()

    assert dialog.add_button.text() == _ADD_TEXT
    assert dialog.quantity_edit.text() == ""


def test_buttons_follow_the_edit_state(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)
    assert dialog.add_button.text() == _ADD_TEXT
    assert dialog.cancel_edit_button.isHidden()
    assert dialog.cancel_edit_button.text() == "Cancelar edição"

    _edit_row(dialog, 0)
    assert dialog.add_button.text() == _SAVE_TEXT
    assert not dialog.cancel_edit_button.isHidden()


def test_saving_replaces_the_item_in_place_and_updates_the_total(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)
    _edit_row(dialog, 1)

    dialog.amount_edit.setText("15,00")
    dialog.add_button.click()

    assert dialog.error_label.text() == ""
    assert dialog.table.rowCount() == 3
    assert _row_texts(dialog, 1) == ["Arroz", "5 KG", "R$ 15,00", "Dieta", "Carboidrato"]
    assert dialog.total_label.text() == "Total da nota: R$ 65,00"
    assert [item.amount for item in dialog.items()] == [2_000, 1_500, 3_000]


def test_saving_restores_the_add_state_and_clears_the_form(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)
    _edit_row(dialog, 0)

    dialog.add_button.click()

    assert dialog.add_button.text() == _ADD_TEXT
    assert dialog.cancel_edit_button.isHidden()
    assert dialog.quantity_edit.text() == ""
    assert dialog.amount_edit.text() == ""


def test_the_edited_item_keeps_its_id_and_expense_id(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)
    _edit_row(dialog, 2)

    dialog.quantity_edit.setText("12")
    dialog.add_button.click()

    edited = dialog.items()[2]
    assert (edited.id, edited.expense_id) == (102, 7)
    assert (edited.quantity_base, edited.unit_input) == (12, "UN")


def test_changing_the_unit_stores_the_quantity_in_base_units(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)
    _edit_row(dialog, 0)

    dialog.unit_combo.setCurrentIndex(dialog.unit_combo.findText("G"))
    dialog.quantity_edit.setText("300")
    dialog.add_button.click()

    edited = dialog.items()[0]
    assert (edited.quantity_base, edited.unit_input) == (300, "G")
    assert _row_texts(dialog, 0)[1] == "300 G"


def test_an_invalid_value_keeps_the_original_item_and_the_edit_mode(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)
    _edit_row(dialog, 0)

    dialog.quantity_edit.setText("abc")
    dialog.add_button.click()

    assert "Quantidade inválida" in dialog.error_label.text()
    assert dialog.items()[0].quantity_base == 500
    assert dialog.add_button.text() == _SAVE_TEXT


def test_changing_the_product_to_a_new_typed_one_registers_it(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)
    _edit_row(dialog, 0)

    dialog.product_combo.setEditText("Patinho")
    dialog.add_button.click()

    vm = ItemCatalogViewModel(session_factory)
    patinho = next(p for p in vm.list_products() if p.name == "Patinho")
    assert dialog.items()[0].product_id == patinho.id
    assert _row_texts(dialog, 0)[0] == "Patinho"


def test_cancel_edit_leaves_the_item_untouched_and_restores_the_form(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)
    before = dialog.items()
    _edit_row(dialog, 0)
    dialog.amount_edit.setText("99,00")

    dialog.cancel_edit_button.click()

    assert dialog.items() == before
    assert dialog.add_button.text() == _ADD_TEXT
    assert dialog.cancel_edit_button.isHidden()
    assert dialog.amount_edit.text() == ""


def test_removing_during_an_edit_cancels_the_edit(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)
    _edit_row(dialog, 0)

    dialog.table.selectRow(2)
    dialog.remove_button.click()
    dialog.add_button.click()  # now a plain "Adicionar" with an empty form

    assert dialog.table.rowCount() == 2
    assert [item.id for item in dialog.items()] == [100, 101]
    assert dialog.add_button.text() == _ADD_TEXT


def test_after_cancelling_adding_appends_again(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = _dialog(session_factory, catalog)
    _edit_row(dialog, 0)
    dialog.cancel_edit_button.click()

    dialog.product_combo.setCurrentIndex(dialog.product_combo.findData(catalog["milk"]))
    dialog.quantity_edit.setText("1")
    dialog.amount_edit.setText("5,00")
    dialog.add_button.click()

    assert dialog.table.rowCount() == 4
    assert _row_texts(dialog, 3)[0] == "Leite"


def test_an_item_of_an_inactive_product_opens_with_its_name_in_the_field(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    ItemCatalogViewModel(session_factory).set_product_active(catalog["meat"], False)
    dialog = _dialog(session_factory, catalog)

    _edit_row(dialog, 0)

    assert dialog.product_combo.currentText() == "Guisado de acém"
    assert dialog.unit_combo.currentText() == "KG"
    assert dialog.quantity_edit.text() == "0,5"
