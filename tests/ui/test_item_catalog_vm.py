"""ItemCatalogViewModel: the use cases behind the "Itens" registration screen.

Every operation returns a ``CatalogResult`` with a pt-BR message on failure; no
operation deletes anything (groups, subgroups and products are only deactivated).
"""

import pytest
from sqlalchemy.orm import Session, sessionmaker

from ui.viewmodels.item_catalog import CatalogResult, ItemCatalogViewModel

SessionFactory = sessionmaker[Session]


@pytest.fixture
def vm(session_factory: SessionFactory) -> ItemCatalogViewModel:
    return ItemCatalogViewModel(session_factory)


def _group_id(vm: ItemCatalogViewModel, name: str) -> int:
    return next(g.id for g in vm.list_groups() if g.name == name)


def test_lists_include_the_migration_seed(vm: ItemCatalogViewModel) -> None:
    diet = _group_id(vm, "Dieta")

    assert {"Dieta", "Besteira", "Limpeza"} <= {g.name for g in vm.list_groups()}
    assert "Carne" in {s.name for s in vm.list_subgroups(diet)}


def test_create_group_returns_the_new_id(vm: ItemCatalogViewModel) -> None:
    result = vm.create_group("  Pets ")

    assert result.ok and result.record_id is not None
    assert "Pets" in {g.name for g in vm.list_groups()}


def test_create_group_rejects_an_empty_name(vm: ItemCatalogViewModel) -> None:
    result = vm.create_group("   ")

    assert not result.ok
    assert "Nome obrigatório" in (result.message or "")


def test_create_group_rejects_a_duplicate_naming_it(vm: ItemCatalogViewModel) -> None:
    result = vm.create_group(" dieta ")

    assert not result.ok
    assert "Já existe" in (result.message or "")
    assert "dieta" in (result.message or "")


def test_rename_group(vm: ItemCatalogViewModel) -> None:
    group_id = vm.create_group("Pets").record_id

    assert vm.rename_group(group_id, "Animais").ok
    assert "Animais" in {g.name for g in vm.list_groups()}


def test_rename_an_unknown_group_reports_it(vm: ItemCatalogViewModel) -> None:
    result = vm.rename_group(987_654, "X")

    assert not result.ok
    assert "987654" in (result.message or "")


def test_deactivate_and_reactivate_a_group(vm: ItemCatalogViewModel) -> None:
    group_id = _group_id(vm, "Limpeza")

    assert vm.set_group_active(group_id, False).ok
    assert next(g for g in vm.list_groups() if g.id == group_id).active is False
    assert vm.set_group_active(group_id, True).ok
    assert next(g for g in vm.list_groups() if g.id == group_id).active is True


def test_create_and_rename_a_subgroup(vm: ItemCatalogViewModel) -> None:
    group_id = vm.create_group("Pets").record_id

    created = vm.create_subgroup(group_id, "Ração")

    assert created.ok
    assert vm.rename_subgroup(created.record_id, "Petisco").ok
    assert [s.name for s in vm.list_subgroups(group_id)] == ["Petisco"]


def test_a_duplicate_subgroup_in_the_same_group_is_refused(
    vm: ItemCatalogViewModel,
) -> None:
    diet = _group_id(vm, "Dieta")

    result = vm.create_subgroup(diet, "Carne")

    assert not result.ok
    assert "Já existe" in (result.message or "")


def test_deactivate_a_subgroup(vm: ItemCatalogViewModel) -> None:
    diet = _group_id(vm, "Dieta")
    carne = next(s.id for s in vm.list_subgroups(diet) if s.name == "Carne")

    assert vm.set_subgroup_active(carne, False).ok
    assert next(s for s in vm.list_subgroups(diet) if s.id == carne).active is False


def _subgroup_id(vm: ItemCatalogViewModel, group_id: int, name: str) -> int:
    return next(s.id for s in vm.list_subgroups(group_id) if s.name == name)


def test_create_product(vm: ItemCatalogViewModel) -> None:
    diet = _group_id(vm, "Dieta")
    carne = _subgroup_id(vm, diet, "Carne")

    result = vm.create_product("Guisado de acém", "mass", diet, carne)

    assert result.ok
    product = next(p for p in vm.list_products() if p.id == result.record_id)
    assert (product.name, product.unit_family, product.subgroup_id) == (
        "Guisado de acém", "mass", carne,
    )


def test_create_product_rejects_an_empty_name(vm: ItemCatalogViewModel) -> None:
    diet = _group_id(vm, "Dieta")

    result = vm.create_product("", "mass", diet, _subgroup_id(vm, diet, "Carne"))

    assert not result.ok
    assert "Nome obrigatório" in (result.message or "")


def test_create_product_rejects_a_subgroup_of_another_group(
    vm: ItemCatalogViewModel,
) -> None:
    diet, treat = _group_id(vm, "Dieta"), _group_id(vm, "Besteira")

    result = vm.create_product("Arroz", "mass", diet, _subgroup_id(vm, treat, "Chocolate"))

    assert not result.ok
    assert result.message


def test_create_product_rejects_an_unknown_unit_family(vm: ItemCatalogViewModel) -> None:
    diet = _group_id(vm, "Dieta")

    result = vm.create_product("Arroz", "weight", diet, _subgroup_id(vm, diet, "Carne"))

    assert not result.ok
    assert "weight" in (result.message or "")


def test_update_and_deactivate_a_product(vm: ItemCatalogViewModel) -> None:
    diet = _group_id(vm, "Dieta")
    carne = _subgroup_id(vm, diet, "Carne")
    product_id = vm.create_product("Arroz", "mass", diet, carne).record_id

    assert vm.update_product(product_id, "Arroz integral", "mass", diet, carne).ok
    assert vm.set_product_active(product_id, False).ok

    product = next(p for p in vm.list_products() if p.id == product_id)
    assert (product.name, product.active) == ("Arroz integral", False)


def test_a_failing_database_returns_a_generic_message(
    session_factory: SessionFactory,
) -> None:
    from tests.ui.person_support import InducedFailure

    vm = ItemCatalogViewModel(session_factory)

    with InducedFailure(session_factory, "INSERT", "item_group"):
        result = vm.create_group("Pets")

    assert result == CatalogResult(
        False, message="Não foi possível salvar o grupo. Nada foi alterado."
    )
