"""ItemCatalogViewModel.resolve_item_refs: typed names to group/subgroup/product ids.

Existing names (ignoring case and accents) are reused; missing ones are created
in ONE unit of work, so any failure leaves the catalog untouched.
"""

import pytest
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.item_support import seed_catalog
from ui.viewmodels.item_catalog import ItemCatalogViewModel

SessionFactory = sessionmaker[Session]


@pytest.fixture
def vm(session_factory: SessionFactory) -> ItemCatalogViewModel:
    return ItemCatalogViewModel(session_factory)


@pytest.fixture
def catalog(session_factory: SessionFactory) -> dict[str, int]:
    return seed_catalog(session_factory)


def _group_names(vm: ItemCatalogViewModel) -> list[str]:
    return [g.name for g in vm.list_groups()]


def test_creates_group_subgroup_and_product_when_all_are_new(
    vm: ItemCatalogViewModel,
) -> None:
    result = vm.resolve_item_refs("Ração", "Pets", "Filhote", "KG")

    assert result.ok and result.refs is not None
    group = next(g for g in vm.list_groups() if g.name == "Pets")
    subgroup = next(s for s in vm.list_subgroups(group.id) if s.name == "Filhote")
    product = next(p for p in vm.list_products() if p.name == "Ração")
    assert result.refs.group_id == group.id
    assert result.refs.subgroup_id == subgroup.id
    assert result.refs.product_id == product.id


def test_new_product_takes_the_family_of_the_unit_and_the_typed_defaults(
    vm: ItemCatalogViewModel,
) -> None:
    result = vm.resolve_item_refs("Suco", "Dieta", "Bebida nova", "ML")

    product = next(p for p in vm.list_products() if p.name == "Suco")
    assert product.unit_family == "volume"
    assert product.group_id == result.refs.group_id
    assert product.subgroup_id == result.refs.subgroup_id


def test_existing_names_are_reused_ignoring_case_and_accents(
    vm: ItemCatalogViewModel, catalog: dict[str, int]
) -> None:
    before = (len(vm.list_groups()), len(vm.list_subgroups()), len(vm.list_products()))

    result = vm.resolve_item_refs(" GUISADO DE ACEM ", "dieta", "CARNE", "KG")

    assert result.ok and result.refs is not None
    assert (result.refs.product_id, result.refs.group_id, result.refs.subgroup_id) == (
        catalog["meat"], catalog["diet"], catalog["meat_sub"],
    )
    after = (len(vm.list_groups()), len(vm.list_subgroups()), len(vm.list_products()))
    assert after == before


def test_an_existing_product_keeps_its_defaults_when_other_group_is_typed(
    vm: ItemCatalogViewModel, catalog: dict[str, int]
) -> None:
    result = vm.resolve_item_refs("Arroz", "Besteira", "Chocolate", "KG")

    assert result.refs.product_id == catalog["rice"]
    assert result.refs.group_id == catalog["treat"]
    assert result.refs.subgroup_id == catalog["choc_sub"]
    rice = next(p for p in vm.list_products() if p.id == catalog["rice"])
    assert (rice.group_id, rice.subgroup_id) == (catalog["diet"], catalog["carb_sub"])


def test_a_subgroup_name_of_another_group_is_not_reused(
    vm: ItemCatalogViewModel, catalog: dict[str, int]
) -> None:
    result = vm.resolve_item_refs("Bala", "Besteira", "Carne", "UN")

    assert result.ok
    assert result.refs.subgroup_id != catalog["meat_sub"]
    names = [s.name for s in vm.list_subgroups(catalog["treat"])]
    assert "Carne" in names


@pytest.mark.parametrize(
    ("kind", "names"),
    [
        ("group", ("Bala", "Besteira", "Doce")),
        ("subgroup", ("Bala", "Besteira", "Chocolate")),
        ("product", ("Arroz", "Dieta", "Carboidrato")),
    ],
)
def test_an_inactive_name_is_refused_naming_it(
    vm: ItemCatalogViewModel, catalog: dict[str, int], kind: str, names: tuple[str, str, str]
) -> None:
    {
        "group": lambda: vm.set_group_active(catalog["treat"], False),
        "subgroup": lambda: vm.set_subgroup_active(catalog["choc_sub"], False),
        "product": lambda: vm.set_product_active(catalog["rice"], False),
    }[kind]()

    result = vm.resolve_item_refs(*names, "UN" if kind != "product" else "KG")

    assert not result.ok and result.refs is None
    assert "inativo" in (result.message or "")
    assert "Itens" in (result.message or "")


@pytest.mark.parametrize(
    "names", [("", "Dieta", "Carne"), ("Arroz", "  ", "Carne"), ("Arroz", "Dieta", "")]
)
def test_an_empty_name_is_refused(
    vm: ItemCatalogViewModel, names: tuple[str, str, str]
) -> None:
    result = vm.resolve_item_refs(*names, "KG")

    assert not result.ok
    assert "Nome obrigatório" in (result.message or "")


def test_a_failure_creates_nothing(
    vm: ItemCatalogViewModel, catalog: dict[str, int]
) -> None:
    vm.set_product_active(catalog["rice"], False)

    result = vm.resolve_item_refs("Arroz", "Pets", "Filhote", "KG")

    assert not result.ok
    assert "Pets" not in _group_names(vm)
    assert "Filhote" not in {s.name for s in vm.list_subgroups()}


def test_an_unknown_unit_for_a_new_product_is_refused(vm: ItemCatalogViewModel) -> None:
    result = vm.resolve_item_refs("Ração", "Pets", "Filhote", "XX")

    assert not result.ok
    assert "Unidade inválida" in (result.message or "")
    assert "Pets" not in _group_names(vm)
