"""ItemsEditorDialog with typed names: filter while typing and register on "Adicionar".

Produto, Grupo and Subgrupo are editable combos. A typed name that exists
(ignoring case and accents) is reused; a missing one is created in the catalog
when the item is added, and stays there even if the note is cancelled.
"""

import pytest
from PySide6.QtTest import QTest
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.item_support import seed_catalog
from ui.viewmodels.item_catalog import ItemCatalogViewModel
from ui.windows.items_editor_dialog import ItemsEditorDialog

SessionFactory = sessionmaker[Session]

_ALL_UNITS: list[str] = ["KG", "G", "L", "ML", "UN"]
_NEED_NAMES = "Informe o produto, o grupo e o subgrupo do item."


@pytest.fixture
def catalog(session_factory: SessionFactory) -> dict[str, int]:
    return seed_catalog(session_factory)


@pytest.fixture
def vm(session_factory: SessionFactory) -> ItemCatalogViewModel:
    return ItemCatalogViewModel(session_factory)


def _units(dialog: ItemsEditorDialog) -> list[str]:
    return [dialog.unit_combo.itemText(i) for i in range(dialog.unit_combo.count())]


def _type_keys(combo: object, text: str) -> None:
    """Type into the combo's line edit; fail (not crash Qt) when it is not editable."""
    line_edit = combo.lineEdit()
    assert line_edit is not None, f"combo is not editable: {combo!r}"
    QTest.keyClicks(line_edit, text)


def _shown(model: object) -> list[str]:
    return [model.index(row, 0).data() for row in range(model.rowCount())]


def _type_item(
    dialog: ItemsEditorDialog, names: tuple[str, str, str], unit: str = "KG"
) -> None:
    """Type product, group and subgroup (in that order), then pick the unit."""
    product, group, subgroup = names
    dialog.product_combo.setEditText(product)
    dialog.group_combo.setEditText(group)
    dialog.subgroup_combo.setEditText(subgroup)
    dialog.unit_combo.setCurrentIndex(_units(dialog).index(unit))


def _add_typed(
    dialog: ItemsEditorDialog,
    names: tuple[str, str, str],
    quantity: str = "1",
    amount: str = "10,00",
    unit: str = "KG",
) -> None:
    _type_item(dialog, names, unit)
    dialog.quantity_edit.setText(quantity)
    dialog.amount_edit.setText(amount)
    dialog.add_button.click()


def test_the_three_name_combos_are_editable(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    assert dialog.product_combo.isEditable()
    assert dialog.group_combo.isEditable()
    assert dialog.subgroup_combo.isEditable()


def test_with_no_products_a_typed_item_registers_everything_missing(
    qt_app: object, session_factory: SessionFactory, vm: ItemCatalogViewModel
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    _add_typed(dialog, ("Ração", "Pets", "Filhote"), "2", "50,00")

    assert dialog.error_label.text() == ""
    assert dialog.table.rowCount() == 1
    assert [dialog.table.item(0, c).text() for c in range(5)] == [
        "Ração", "2 KG", "R$ 50,00", "Pets", "Filhote",
    ]
    product = next(p for p in vm.list_products() if p.name == "Ração")
    item = dialog.items()[0]
    assert (item.product_id, item.quantity_base, item.amount) == (product.id, 2_000, 5_000)
    assert item.group_id == next(g.id for g in vm.list_groups() if g.name == "Pets")
    assert product.unit_family == "mass"


def test_a_new_product_in_an_existing_group_reuses_the_group(
    qt_app: object, session_factory: SessionFactory, vm: ItemCatalogViewModel
) -> None:
    groups_before = len(vm.list_groups())
    dialog = ItemsEditorDialog(session_factory)

    _add_typed(dialog, ("Arroz", "Dieta", "Carboidrato"), "5", "10,00")

    assert dialog.table.rowCount() == 1
    assert len(vm.list_groups()) == groups_before
    rice = next(p for p in vm.list_products() if p.name == "Arroz")
    assert dialog.items()[0].subgroup_id == rice.subgroup_id


def test_typing_filters_the_product_list_ignoring_accents(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)
    dialog.product_combo.setEditText("")

    _type_keys(dialog.product_combo, "acem")

    assert _shown(dialog.product_filter) == ["Guisado de acém"]


def test_typing_filters_the_group_and_subgroup_lists(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)
    dialog.group_combo.setEditText("")

    _type_keys(dialog.group_combo, "DIE")
    assert _shown(dialog.group_filter) == ["Dieta"]
    dialog.group_combo.setEditText("Dieta")
    dialog.subgroup_combo.setEditText("")
    _type_keys(dialog.subgroup_combo, "carb")
    assert _shown(dialog.subgroup_filter) == ["Carboidrato"]


def test_an_existing_name_typed_differently_is_reused(
    qt_app: object,
    session_factory: SessionFactory,
    catalog: dict[str, int],
    vm: ItemCatalogViewModel,
) -> None:
    products_before = len(vm.list_products())
    dialog = ItemsEditorDialog(session_factory)

    _add_typed(dialog, (" guisado de acem ", "dieta", "carne"), "0,5", "20,00")

    assert dialog.items()[0].product_id == catalog["meat"]
    assert dialog.items()[0].subgroup_id == catalog["meat_sub"]
    assert len(vm.list_products()) == products_before


def test_an_existing_product_typed_fills_its_unit_group_and_subgroup(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    dialog.product_combo.setEditText("leite")

    assert _units(dialog) == ["L", "ML"]
    assert dialog.group_combo.currentData() == catalog["diet"]
    assert dialog.subgroup_combo.currentData() == catalog["carb_sub"]


def test_a_new_product_name_offers_every_unit(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    dialog.product_combo.setEditText("Feijão")

    assert _units(dialog) == _ALL_UNITS


def test_the_chosen_unit_is_kept_while_typing_a_new_name(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)
    dialog.product_combo.setEditText("Fei")
    dialog.unit_combo.setCurrentIndex(_ALL_UNITS.index("UN"))

    dialog.product_combo.setEditText("Feijão")

    assert dialog.unit_combo.currentText() == "UN"


def test_a_new_group_leaves_the_subgroup_list_empty(
    qt_app: object, session_factory: SessionFactory, catalog: dict[str, int]
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    dialog.group_combo.setEditText("Pets")

    assert dialog.subgroup_combo.count() == 0


def test_a_subgroup_name_of_another_group_is_created_in_the_typed_group(
    qt_app: object,
    session_factory: SessionFactory,
    catalog: dict[str, int],
    vm: ItemCatalogViewModel,
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    _add_typed(dialog, ("Bala", "Besteira", "Carne"), "3", "6,00", unit="UN")

    item = dialog.items()[0]
    assert item.group_id == catalog["treat"]
    assert item.subgroup_id != catalog["meat_sub"]
    assert "Carne" in {s.name for s in vm.list_subgroups(catalog["treat"])}


def test_an_invalid_quantity_registers_nothing(
    qt_app: object, session_factory: SessionFactory, vm: ItemCatalogViewModel
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    _add_typed(dialog, ("Ração", "Pets", "Filhote"), "abc", "50,00")

    assert dialog.table.rowCount() == 0
    assert "Quantidade inválida" in dialog.error_label.text()
    assert vm.list_products() == []
    assert "Pets" not in {g.name for g in vm.list_groups()}


def test_an_invalid_amount_registers_nothing(
    qt_app: object, session_factory: SessionFactory, vm: ItemCatalogViewModel
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    _add_typed(dialog, ("Ração", "Pets", "Filhote"), "1", "0")

    assert dialog.table.rowCount() == 0
    assert vm.list_products() == []


@pytest.mark.parametrize(
    "names", [("", "Pets", "Filhote"), ("Ração", "", "Filhote"), ("Ração", "Pets", " ")]
)
def test_an_empty_name_shows_the_message_and_registers_nothing(
    qt_app: object,
    session_factory: SessionFactory,
    vm: ItemCatalogViewModel,
    names: tuple[str, str, str],
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    _add_typed(dialog, names)

    assert dialog.error_label.text() == _NEED_NAMES
    assert dialog.table.rowCount() == 0
    assert vm.list_products() == []


def test_an_inactive_product_typed_is_refused(
    qt_app: object,
    session_factory: SessionFactory,
    catalog: dict[str, int],
    vm: ItemCatalogViewModel,
) -> None:
    vm.set_product_active(catalog["rice"], False)
    dialog = ItemsEditorDialog(session_factory)

    _add_typed(dialog, ("Arroz", "Dieta", "Carboidrato"), "5", "10,00")

    assert dialog.table.rowCount() == 0
    assert "inativo" in dialog.error_label.text()


def test_a_registered_product_joins_the_combo_list(
    qt_app: object, session_factory: SessionFactory, vm: ItemCatalogViewModel
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    _add_typed(dialog, ("Ração", "Pets", "Filhote"))

    product = next(p for p in vm.list_products() if p.name == "Ração")
    assert dialog.product_combo.findData(product.id) >= 0
    assert dialog.group_combo.findText("Pets") >= 0


def test_the_same_new_name_twice_registers_it_once(
    qt_app: object, session_factory: SessionFactory, vm: ItemCatalogViewModel
) -> None:
    dialog = ItemsEditorDialog(session_factory)

    _add_typed(dialog, ("Ração", "Pets", "Filhote"))
    _add_typed(dialog, ("ração", "pets", "filhote"))

    assert dialog.table.rowCount() == 2
    assert [p.name for p in vm.list_products()] == ["Ração"]
    assert dialog.items()[0].product_id == dialog.items()[1].product_id


def test_cancelling_the_note_keeps_the_registered_names(
    qt_app: object, session_factory: SessionFactory, vm: ItemCatalogViewModel
) -> None:
    dialog = ItemsEditorDialog(session_factory)
    _add_typed(dialog, ("Ração", "Pets", "Filhote"))

    dialog.reject()

    assert [p.name for p in vm.list_products()] == ["Ração"]
    assert "Pets" in {g.name for g in vm.list_groups()}
