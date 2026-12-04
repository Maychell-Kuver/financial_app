"""View tests for CategoriesDialog and CategoryFormDialog (RED phase).

Offscreen Qt against a real migrated SQLite. Contract: ``CategoriesDialog(
session_factory, parent)`` exposes ``table`` (columns Nome, Situação),
``new_button`` ("Cadastrar"), ``edit_button`` ("Editar"), ``deactivate_button``
("Desativar"), ``reactivate_button`` ("Reativar"), ``close_button`` ("Fechar"),
``status_label`` and ``selected_category()``. ``CategoryFormDialog(viewmodel,
category_id, parent)`` exposes ``name_edit``, ``error_label`` and ``on_accept``.
The built-in "Devem" can be neither edited nor deactivated; nothing deletes.
"""

import os

import pytest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import CategoryRepository
from ui.unit_of_work import unit_of_work
from ui.viewmodels.category_management import CategoryManagementViewModel
from ui.windows.categories_dialog import CategoriesDialog
from ui.windows.category_form_dialog import CategoryFormDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SessionFactory = sessionmaker[Session]


def _seed(session_factory: SessionFactory) -> None:
    with unit_of_work(session_factory) as session:
        repo = CategoryRepository(session)
        repo.add(name="Devem", requires_debtor=True)
        repo.add(name="Mercado", requires_debtor=False)


def _stored(session_factory: SessionFactory) -> list[tuple[str, int]]:
    with unit_of_work(session_factory) as session:
        rows = session.execute(text("SELECT name, active FROM category ORDER BY id"))
        return [(name, active) for name, active in rows]


def _row_texts(dialog: CategoriesDialog, row: int) -> list[str]:
    return [dialog.table.item(row, c).text() for c in range(2)]


@pytest.fixture(autouse=True)
def _flush_pending_timers(qt_app: object) -> None:
    QApplication.processEvents()


def test_headers_and_buttons_are_pt_br(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = CategoriesDialog(session_factory)

    headers = [
        dialog.table.horizontalHeaderItem(c).text()
        for c in range(dialog.table.columnCount())
    ]
    assert headers == ["Nome", "Situação"]
    assert dialog.windowTitle() == "Categorias"
    assert dialog.new_button.text() == "Cadastrar"
    assert dialog.edit_button.text() == "Editar"
    assert dialog.deactivate_button.text() == "Desativar"
    assert dialog.reactivate_button.text() == "Reativar"
    assert dialog.close_button.text() == "Fechar"
    assert dialog.new_button.isEnabled()


def test_lists_categories_with_status(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _seed(session_factory)
    with unit_of_work(session_factory) as session:
        repo = CategoryRepository(session)
        repo.set_active(repo.create("Pets"), False)

    dialog = CategoriesDialog(session_factory)

    assert dialog.table.rowCount() == 3
    assert _row_texts(dialog, 0) == ["Devem", "Ativa"]
    assert _row_texts(dialog, 1) == ["Mercado", "Ativa"]
    assert _row_texts(dialog, 2) == ["Pets", "Inativa"]


def test_no_selection_disables_row_actions(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _seed(session_factory)
    dialog = CategoriesDialog(session_factory)

    assert dialog.selected_category() is None
    assert not dialog.edit_button.isEnabled()
    assert not dialog.deactivate_button.isEnabled()
    assert not dialog.reactivate_button.isEnabled()


def test_builtin_devem_cannot_be_edited_or_deactivated(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _seed(session_factory)
    dialog = CategoriesDialog(session_factory)

    dialog.table.selectRow(0)

    assert dialog.selected_category().name == "Devem"
    assert not dialog.edit_button.isEnabled()
    assert not dialog.deactivate_button.isEnabled()
    assert not dialog.reactivate_button.isEnabled()


def test_regular_category_can_be_edited_and_deactivated_not_reactivated(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _seed(session_factory)
    dialog = CategoriesDialog(session_factory)

    dialog.table.selectRow(1)

    assert dialog.edit_button.isEnabled()
    assert dialog.deactivate_button.isEnabled()
    assert not dialog.reactivate_button.isEnabled()


def test_deactivate_then_reactivate_updates_table_and_database(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _seed(session_factory)
    dialog = CategoriesDialog(session_factory)
    dialog.table.selectRow(1)

    dialog.deactivate_button.click()

    assert _stored(session_factory)[1] == ("Mercado", 0)
    assert _row_texts(dialog, 1) == ["Mercado", "Inativa"]
    dialog.table.selectRow(1)
    assert dialog.reactivate_button.isEnabled()
    assert not dialog.deactivate_button.isEnabled()

    dialog.reactivate_button.click()

    assert _stored(session_factory)[1] == ("Mercado", 1)
    assert _row_texts(dialog, 1) == ["Mercado", "Ativa"]


def test_no_delete_action_exists(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = CategoriesDialog(session_factory)

    labels = {b.text().lower() for b in dialog.findChildren(QPushButton)}
    assert not {x for x in labels if "excluir" in x or "remov" in x}
    assert not hasattr(dialog, "delete_button")


def test_form_creates_a_category_and_accepts(
    qt_app: object, session_factory: SessionFactory
) -> None:
    form = CategoryFormDialog(CategoryManagementViewModel(session_factory), None)
    assert form.windowTitle() == "Nova categoria"
    form.name_edit.setText("Pets")

    form.on_accept()

    assert form.result() == QDialog.DialogCode.Accepted
    assert _stored(session_factory) == [("Pets", 1)]


def test_form_shows_error_and_stays_open_on_duplicate(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _seed(session_factory)
    form = CategoryFormDialog(CategoryManagementViewModel(session_factory), None)
    form.name_edit.setText("mercado")

    form.on_accept()

    assert form.result() != QDialog.DialogCode.Accepted
    assert form.error_label.text() == "Já existe uma categoria chamada 'mercado'."
    assert form.name_edit.text() == "mercado"


def test_form_edit_mode_prefills_and_renames(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _seed(session_factory)
    viewmodel = CategoryManagementViewModel(session_factory)
    category_id = viewmodel.list_rows()[1].id
    form = CategoryFormDialog(viewmodel, category_id)
    assert form.windowTitle() == "Editar categoria"
    assert form.name_edit.text() == "Mercado"
    form.name_edit.setText("Feira")

    form.on_accept()

    assert form.result() == QDialog.DialogCode.Accepted
    assert _stored(session_factory)[1] == ("Feira", 1)
