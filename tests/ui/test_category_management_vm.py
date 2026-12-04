"""CategoryManagementViewModel tests against a real migrated SQLite (RED phase).

Contract: ``list_rows`` (``CategoryRow`` sorted by name), ``get_name``,
``create``, ``rename``, ``deactivate``, ``reactivate`` returning
``CategoryOperationResult(ok, message, category_id)``. No delete method. The
built-in "Devem" is refused with a pt-BR message and stays untouched.
"""

import json
import logging

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import CategoryRepository
from ui.dto import CategoryOperationResult, CategoryRow
from ui.unit_of_work import unit_of_work
from ui.viewmodels.category_management import (
    CategoryLoadError,
    CategoryManagementViewModel,
)

SessionFactory = sessionmaker[Session]
BUILTIN_MESSAGE = "A categoria 'Devem' é padrão do sistema e não pode ser alterada."


def _seed(session_factory: SessionFactory) -> dict[str, int]:
    with unit_of_work(session_factory) as session:
        repo = CategoryRepository(session)
        return {
            "devem": repo.add(name="Devem", requires_debtor=True),
            "mercado": repo.add(name="Mercado", requires_debtor=False),
        }


def _stored(session_factory: SessionFactory) -> list[tuple[str, int]]:
    with unit_of_work(session_factory) as session:
        rows = session.execute(text("SELECT name, active FROM category ORDER BY id"))
        return [(name, active) for name, active in rows]


@pytest.fixture
def vm(session_factory: SessionFactory) -> CategoryManagementViewModel:
    return CategoryManagementViewModel(session_factory)


def test_list_rows_sorted_with_status_and_builtin_flag(
    vm: CategoryManagementViewModel, session_factory: SessionFactory
) -> None:
    ids = _seed(session_factory)
    pets = vm.create("pets").category_id
    vm.deactivate(pets)

    rows = vm.list_rows()

    assert rows == [
        CategoryRow(ids["devem"], "Devem", "Ativa", True, True),
        CategoryRow(ids["mercado"], "Mercado", "Ativa", True, False),
        CategoryRow(pets, "pets", "Inativa", False, False),
    ]


def test_create_persists_trimmed_active_category(
    vm: CategoryManagementViewModel, session_factory: SessionFactory
) -> None:
    result = vm.create("  Pets ")

    assert isinstance(result, CategoryOperationResult)
    assert result.ok is True and result.category_id is not None
    assert _stored(session_factory) == [("Pets", 1)]


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("  ", "Informe o nome da categoria."),
        ("mercado", "Já existe uma categoria chamada 'mercado'."),
        ("DEVEM", "Já existe uma categoria chamada 'DEVEM'."),
    ],
)
def test_create_rejects_invalid_names_and_stores_nothing(
    vm: CategoryManagementViewModel,
    session_factory: SessionFactory,
    name: str,
    message: str,
) -> None:
    _seed(session_factory)

    result = vm.create(name)

    assert result.ok is False and result.message == message
    assert [n for n, _ in _stored(session_factory)] == ["Devem", "Mercado"]


def test_rename_updates_the_name(
    vm: CategoryManagementViewModel, session_factory: SessionFactory
) -> None:
    ids = _seed(session_factory)

    result = vm.rename(ids["mercado"], " Feira ")

    assert result.ok is True and result.category_id == ids["mercado"]
    assert _stored(session_factory) == [("Devem", 1), ("Feira", 1)]


def test_rename_to_a_taken_name_is_rejected(
    vm: CategoryManagementViewModel, session_factory: SessionFactory
) -> None:
    ids = _seed(session_factory)
    other = vm.create("Casa").category_id

    result = vm.rename(other, "mercado")

    assert result.ok is False
    assert result.message == "Já existe uma categoria chamada 'mercado'."
    assert ("Casa", 1) in _stored(session_factory)
    assert ids["mercado"]


def test_rename_to_its_own_name_with_other_case_is_ok(
    vm: CategoryManagementViewModel,
) -> None:
    category_id = vm.create("pets").category_id

    assert vm.rename(category_id, "Pets").ok is True


def test_builtin_cannot_be_renamed_or_deactivated(
    vm: CategoryManagementViewModel, session_factory: SessionFactory
) -> None:
    ids = _seed(session_factory)

    renamed = vm.rename(ids["devem"], "Outro")
    deactivated = vm.deactivate(ids["devem"])

    assert (renamed.ok, renamed.message) == (False, BUILTIN_MESSAGE)
    assert (deactivated.ok, deactivated.message) == (False, BUILTIN_MESSAGE)
    assert _stored(session_factory)[0] == ("Devem", 1)


def test_deactivate_and_reactivate_toggle_the_flag(
    vm: CategoryManagementViewModel, session_factory: SessionFactory
) -> None:
    ids = _seed(session_factory)

    assert vm.deactivate(ids["mercado"]).ok is True
    assert _stored(session_factory)[1] == ("Mercado", 0)
    assert vm.reactivate(ids["mercado"]).ok is True
    assert _stored(session_factory)[1] == ("Mercado", 1)


@pytest.mark.parametrize("operation", ["rename", "deactivate", "reactivate"])
def test_unknown_id_gives_not_found_message(
    vm: CategoryManagementViewModel, operation: str
) -> None:
    args = (999, "X") if operation == "rename" else (999,)

    result = getattr(vm, operation)(*args)

    assert result.ok is False
    assert result.message == "Categoria não encontrada (id 999)."


def test_get_name_returns_the_stored_name(
    vm: CategoryManagementViewModel, session_factory: SessionFactory
) -> None:
    ids = _seed(session_factory)

    assert vm.get_name(ids["mercado"]) == "Mercado"


def test_get_name_unknown_id_raises_load_error(vm: CategoryManagementViewModel) -> None:
    with pytest.raises(CategoryLoadError, match="Categoria não encontrada"):
        vm.get_name(999)


def test_failure_rolls_back_logs_json_and_returns_generic_message(
    vm: CategoryManagementViewModel,
    session_factory: SessionFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    ids = _seed(session_factory)
    with unit_of_work(session_factory) as session:
        session.execute(
            text(
                "CREATE TRIGGER fail_cat_update BEFORE UPDATE ON category "
                "BEGIN SELECT RAISE(ABORT, 'induced failure'); END"
            )
        )

    with caplog.at_level(logging.ERROR):
        result = vm.rename(ids["mercado"], "Feira")

    assert result.ok is False
    assert result.message == "Não foi possível salvar a categoria. Nada foi alterado."
    assert ("Mercado", 1) in _stored(session_factory)
    events = [json.loads(r.getMessage()) for r in caplog.records]
    assert any(e.get("event") == "category_operation_failed" for e in events)


def test_there_is_no_delete_operation(vm: CategoryManagementViewModel) -> None:
    assert not any("delete" in name or "remove" in name for name in dir(vm))
