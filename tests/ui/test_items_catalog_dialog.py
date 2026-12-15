"""Headless Qt tests for ItemsCatalogDialog ("Itens": Grupos, Subgrupos, Produtos)."""

import pytest
from PySide6.QtWidgets import QTableWidget
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.item_support import seed_catalog
from ui.windows.items_catalog_dialog import ItemsCatalogDialog

SessionFactory = sessionmaker[Session]


def _column(table: QTableWidget, column: int) -> list[str]:
    return [table.item(row, column).text() for row in range(table.rowCount())]


def _headers(table: QTableWidget) -> list[str]:
    return [table.horizontalHeaderItem(i).text() for i in range(table.columnCount())]


def _select_row(table: QTableWidget, text: str, column: int = 0) -> None:
    row = _column(table, column).index(text)
    table.selectRow(row)


@pytest.fixture
def dialog(qt_app: object, session_factory: SessionFactory) -> ItemsCatalogDialog:
    return ItemsCatalogDialog(session_factory)


def test_title_and_the_three_tabs(dialog: ItemsCatalogDialog) -> None:
    titles = [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())]

    assert dialog.windowTitle() == "Itens"
    assert titles == ["Grupos", "Subgrupos", "Produtos"]


def test_table_headers(dialog: ItemsCatalogDialog) -> None:
    assert _headers(dialog.groups_table) == ["Nome", "Situação"]
    assert _headers(dialog.subgroups_table) == ["Grupo", "Nome", "Situação"]
    assert _headers(dialog.products_table) == [
        "Nome", "Unidade", "Grupo", "Subgrupo", "Situação",
    ]


def test_buttons(dialog: ItemsCatalogDialog) -> None:
    assert dialog.new_button.text() == "Cadastrar"
    assert dialog.edit_button.text() == "Editar"
    assert dialog.deactivate_button.text() == "Desativar"
    assert dialog.reactivate_button.text() == "Reativar"
    assert dialog.close_button.text() == "Fechar"


def test_groups_tab_lists_the_seeded_groups_sorted(dialog: ItemsCatalogDialog) -> None:
    names = _column(dialog.groups_table, 0)

    assert {"Dieta", "Besteira", "Limpeza"} <= set(names)
    assert names == sorted(names, key=str.casefold)
    assert set(_column(dialog.groups_table, 1)) == {"Ativo"}


def test_subgroups_tab_shows_each_subgroup_with_its_group(
    dialog: ItemsCatalogDialog,
) -> None:
    pairs = set(zip(_column(dialog.subgroups_table, 0), _column(dialog.subgroups_table, 1)))

    assert ("Dieta", "Carne") in pairs
    assert ("Besteira", "Chocolate") in pairs


def test_products_tab_shows_the_registered_products(
    qt_app: object, session_factory: SessionFactory
) -> None:
    seed_catalog(session_factory)

    dialog = ItemsCatalogDialog(session_factory)

    rows = [
        tuple(dialog.products_table.item(r, c).text() for c in range(5))
        for r in range(dialog.products_table.rowCount())
    ]
    assert ("Arroz", "Massa", "Dieta", "Carboidrato", "Ativo") in rows
    assert ("Chocolate", "Unidade", "Besteira", "Chocolate", "Ativo") in rows
    assert ("Leite", "Volume", "Dieta", "Carboidrato", "Ativo") in rows


def test_action_buttons_follow_the_selection_of_the_current_tab(
    dialog: ItemsCatalogDialog,
) -> None:
    assert not dialog.edit_button.isEnabled()
    assert not dialog.deactivate_button.isEnabled()
    assert not dialog.reactivate_button.isEnabled()

    _select_row(dialog.groups_table, "Dieta")

    assert dialog.edit_button.isEnabled()
    assert dialog.deactivate_button.isEnabled()
    assert not dialog.reactivate_button.isEnabled()


def test_deactivating_and_reactivating_a_group(dialog: ItemsCatalogDialog) -> None:
    _select_row(dialog.groups_table, "Limpeza")

    dialog.deactivate_button.click()
    row = _column(dialog.groups_table, 0).index("Limpeza")
    assert dialog.groups_table.item(row, 1).text() == "Inativo"

    _select_row(dialog.groups_table, "Limpeza")
    assert dialog.reactivate_button.isEnabled()
    dialog.reactivate_button.click()
    row = _column(dialog.groups_table, 0).index("Limpeza")
    assert dialog.groups_table.item(row, 1).text() == "Ativo"


def test_deactivating_a_subgroup_from_its_tab(dialog: ItemsCatalogDialog) -> None:
    dialog.tabs.setCurrentIndex(1)
    row = list(zip(_column(dialog.subgroups_table, 0), _column(dialog.subgroups_table, 1))).index(
        ("Dieta", "Carne")
    )
    dialog.subgroups_table.selectRow(row)

    dialog.deactivate_button.click()

    assert dialog.subgroups_table.item(row, 2).text() == "Inativo"


def test_close_button_rejects_the_dialog(dialog: ItemsCatalogDialog) -> None:
    dialog.show()

    dialog.close_button.click()

    assert not dialog.isVisible()
