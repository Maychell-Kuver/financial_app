"""Headless Qt tests for ItemsEditorDialog, the "Adicionar itens" window.

A small form on top adds one item at a time to the table; the footer shows
"Total da nota: R$ X" and OK is refused while the note has no item.
"""

import pytest
from PySide6.QtWidgets import QDialog
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.item_support import sample_items, seed_catalog
from ui.windows.items_editor_dialog import ItemsEditorDialog

SessionFactory = sessionmaker[Session]


@pytest.fixture
def catalog(session_factory: SessionFactory) -> dict[str, int]:
    return seed_catalog(session_factory)


def _select(combo: object, data: int) -> None:
    index = combo.findData(data)
    assert index >= 0, f"no combo entry for {data}"
    combo.setCurrentIndex(index)


def _units(dialog: ItemsEditorDialog) -> list[str]:
    return [dialog.unit_combo.itemText(i) for i in range(dialog.unit_combo.count())]


def _add(dialog: ItemsEditorDialog, product: int, quantity: str, amount: str) -> None:
    _select(dialog.product_combo, product)
    dialog.quantity_edit.setText(quantity)
    dialog.amount_edit.setText(amount)
    dialog.add_button.click()


def test_starts_empty_with_a_zero_total(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    assert dialog.table.rowCount() == 0
    assert dialog.items() == []
    assert dialog.total_label.text() == "Total da nota: R$ 0,00"
    assert [dialog.table.horizontalHeaderItem(i).text() for i in range(5)] == [
        "Produto", "Quantidade", "Valor", "Grupo", "Subgrupo",
    ]


def test_choosing_a_product_fills_unit_group_and_subgroup(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    _select(dialog.product_combo, catalog["meat"])

    assert dialog.unit_combo.currentText() == "KG"
    assert dialog.group_combo.currentData() == catalog["diet"]
    assert dialog.subgroup_combo.currentData() == catalog["meat_sub"]


def test_units_offered_follow_the_product_family(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    _select(dialog.product_combo, catalog["meat"])
    assert _units(dialog) == ["KG", "G"]
    _select(dialog.product_combo, catalog["milk"])
    assert _units(dialog) == ["L", "ML"]
    assert dialog.unit_combo.currentText() == "L"
    _select(dialog.product_combo, catalog["choc"])
    assert _units(dialog) == ["UN"]


def test_subgroup_combo_only_lists_the_selected_group(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)
    _select(dialog.product_combo, catalog["meat"])

    names = {
        dialog.subgroup_combo.itemText(i) for i in range(dialog.subgroup_combo.count())
    }

    assert "Carne" in names and "Chocolate" not in names
    _select(dialog.group_combo, catalog["treat"])
    names = {
        dialog.subgroup_combo.itemText(i) for i in range(dialog.subgroup_combo.count())
    }
    assert "Chocolate" in names and "Carne" not in names


def test_adding_the_example_items_sums_the_total(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    _add(dialog, catalog["meat"], "0,5", "20,00")
    _add(dialog, catalog["rice"], "5", "10,00")
    _add(dialog, catalog["choc"], "6", "30,00")

    assert dialog.table.rowCount() == 3
    assert dialog.total_label.text() == "Total da nota: R$ 60,00"
    assert [(i.quantity_base, i.amount) for i in dialog.items()] == [
        (500, 2_000), (5_000, 1_000), (6, 3_000),
    ]
    assert [dialog.table.item(0, c).text() for c in range(5)] == [
        "Guisado de acém", "0,5 KG", "R$ 20,00", "Dieta", "Carne",
    ]


def test_the_unit_can_be_changed_to_grams(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)
    _select(dialog.product_combo, catalog["meat"])
    dialog.unit_combo.setCurrentIndex(_units(dialog).index("G"))

    _add(dialog, catalog["meat"], "500", "20,00")

    assert dialog.items()[0].quantity_base == 500
    assert dialog.items()[0].unit_input == "G"


def test_a_bad_quantity_shows_the_error_and_adds_nothing(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    _add(dialog, catalog["meat"], "abc", "20,00")

    assert dialog.table.rowCount() == 0
    assert "Quantidade inválida" in dialog.error_label.text()


def test_adding_clears_the_typed_fields_and_the_error(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)
    _add(dialog, catalog["meat"], "abc", "20,00")

    dialog.quantity_edit.setText("1")
    dialog.add_button.click()

    assert dialog.error_label.text() == ""
    assert dialog.quantity_edit.text() == "" and dialog.amount_edit.text() == ""


def test_removing_the_selected_item_updates_the_total(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)
    _add(dialog, catalog["meat"], "0,5", "20,00")
    _add(dialog, catalog["rice"], "5", "10,00")

    dialog.table.selectRow(0)
    dialog.remove_button.click()

    assert dialog.table.rowCount() == 1
    assert dialog.total_label.text() == "Total da nota: R$ 10,00"
    assert [i.product_id for i in dialog.items()] == [catalog["rice"]]


def test_initial_items_are_shown_and_summed(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory, sample_items(catalog))

    assert dialog.table.rowCount() == 3
    assert dialog.total_label.text() == "Total da nota: R$ 60,00"
    assert len(dialog.items()) == 3


def test_ok_is_refused_without_items(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    dialog.on_accept()

    assert dialog.result() != QDialog.DialogCode.Accepted
    assert "ao menos um item" in dialog.error_label.text()


def test_ok_accepts_when_there_are_items(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory, sample_items(catalog))

    dialog.on_accept()

    assert dialog.result() == QDialog.DialogCode.Accepted


def test_inactive_products_and_groups_are_not_offered(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    from ui.viewmodels.item_catalog import ItemCatalogViewModel

    vm = ItemCatalogViewModel(session_factory)
    vm.set_product_active(catalog["rice"], False)
    vm.set_group_active(catalog["treat"], False)

    dialog = ItemsEditorDialog(session_factory)

    assert dialog.product_combo.findData(catalog["rice"]) == -1
    assert dialog.product_combo.findData(catalog["meat"]) >= 0
    assert dialog.group_combo.findData(catalog["treat"]) == -1
