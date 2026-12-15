"""Repositories of the item catalog: groups, subgroups and products.

Groups and subgroups classify the items of a purchase; they are separate from
the expense ``Category``. Nothing is ever deleted, only deactivated.
"""

import pytest
from sqlalchemy.orm import Session

from db.repositories import (
    DuplicateItemNameError,
    InvalidRecordValueError,
    ItemGroupRepository,
    ItemSubgroupRepository,
    ProductRepository,
    RecordNotFoundError,
)


def test_the_migration_seed_is_visible_through_the_repositories(session: Session) -> None:
    groups = {g.name for g in ItemGroupRepository(session).list_records()}
    diet = next(
        g for g in ItemGroupRepository(session).list_records() if g.name == "Dieta"
    )
    subgroups = {
        s.name for s in ItemSubgroupRepository(session).list_records(diet.id)
    }

    assert {"Dieta", "Besteira", "Limpeza"} <= groups
    assert {"Carne", "Carboidrato"} <= subgroups


# --- groups ----------------------------------------------------------------


def test_create_group_returns_an_active_group(session: Session) -> None:
    repo = ItemGroupRepository(session)

    group_id = repo.create("  Pets ")

    record = repo.get(group_id)
    assert (record.name, record.active) == ("Pets", True)


def test_group_names_are_unique_ignoring_case_and_spaces(session: Session) -> None:
    repo = ItemGroupRepository(session)
    repo.create("Pets")

    with pytest.raises(DuplicateItemNameError, match="pets"):
        repo.create(" pets ")


def test_rename_group_and_reject_a_taken_name(session: Session) -> None:
    repo = ItemGroupRepository(session)
    first = repo.create("Pets")
    repo.create("Casa")

    repo.rename(first, "Animais")

    assert repo.get(first).name == "Animais"
    with pytest.raises(DuplicateItemNameError):
        repo.rename(first, "Casa")


def test_set_group_active_toggles_the_flag(session: Session) -> None:
    repo = ItemGroupRepository(session)
    group_id = repo.create("Pets")

    repo.set_active(group_id, False)
    assert repo.get(group_id).active is False

    repo.set_active(group_id, True)
    assert repo.get(group_id).active is True


def test_group_operations_on_an_unknown_id_raise(session: Session) -> None:
    repo = ItemGroupRepository(session)

    with pytest.raises(RecordNotFoundError):
        repo.rename(987_654, "X")
    with pytest.raises(RecordNotFoundError):
        repo.set_active(987_654, False)
    assert repo.get(987_654) is None


def test_list_groups_is_sorted_by_name_ignoring_case(session: Session) -> None:
    repo = ItemGroupRepository(session)
    repo.create("zebra")
    repo.create("Abacate")

    names = [g.name for g in repo.list_records()]

    assert names == sorted(names, key=str.casefold)


# --- subgroups -------------------------------------------------------------


def test_create_subgroup_belongs_to_its_group(session: Session) -> None:
    group_id = ItemGroupRepository(session).create("Pets")
    repo = ItemSubgroupRepository(session)

    sub_id = repo.create(group_id, "Ração")

    record = repo.get(sub_id)
    assert (record.group_id, record.name, record.active) == (group_id, "Ração", True)


def test_the_same_subgroup_name_may_exist_in_two_groups(session: Session) -> None:
    groups = ItemGroupRepository(session)
    first, second = groups.create("Pets"), groups.create("Casa")
    repo = ItemSubgroupRepository(session)

    repo.create(first, "Outros")
    repo.create(second, "Outros")

    assert len(repo.list_records(first)) == 1
    assert len(repo.list_records(second)) == 1


def test_a_subgroup_name_is_unique_inside_its_group(session: Session) -> None:
    group_id = ItemGroupRepository(session).create("Pets")
    repo = ItemSubgroupRepository(session)
    repo.create(group_id, "Ração")

    with pytest.raises(DuplicateItemNameError, match="ração"):
        repo.create(group_id, " ração")


def test_create_subgroup_in_an_unknown_group_raises(session: Session) -> None:
    with pytest.raises(RecordNotFoundError):
        ItemSubgroupRepository(session).create(987_654, "X")


def test_rename_and_deactivate_a_subgroup(session: Session) -> None:
    group_id = ItemGroupRepository(session).create("Pets")
    repo = ItemSubgroupRepository(session)
    sub_id = repo.create(group_id, "Ração")

    repo.rename(sub_id, "Petisco")
    repo.set_active(sub_id, False)

    record = repo.get(sub_id)
    assert (record.name, record.active) == ("Petisco", False)


def test_list_subgroups_without_a_group_returns_all(session: Session) -> None:
    groups = ItemGroupRepository(session)
    repo = ItemSubgroupRepository(session)
    mine = repo.create(groups.create("Pets"), "Ração")

    assert mine in {s.id for s in repo.list_records()}


# --- products --------------------------------------------------------------


def _group_and_subgroup(session: Session) -> tuple[int, int]:
    group_id = ItemGroupRepository(session).create("Pets")
    return group_id, ItemSubgroupRepository(session).create(group_id, "Ração")


def test_create_product_round_trips(session: Session) -> None:
    group_id, sub_id = _group_and_subgroup(session)
    repo = ProductRepository(session)

    product_id = repo.create("Ração premium", "mass", group_id, sub_id)

    record = repo.get(product_id)
    assert (record.name, record.unit_family, record.group_id, record.subgroup_id) == (
        "Ração premium", "mass", group_id, sub_id,
    )
    assert record.active is True


def test_product_names_are_unique_ignoring_case(session: Session) -> None:
    group_id, sub_id = _group_and_subgroup(session)
    repo = ProductRepository(session)
    repo.create("Arroz", "mass", group_id, sub_id)

    with pytest.raises(DuplicateItemNameError):
        repo.create(" arroz ", "mass", group_id, sub_id)


def test_product_rejects_an_unknown_unit_family(session: Session) -> None:
    group_id, sub_id = _group_and_subgroup(session)

    with pytest.raises(InvalidRecordValueError, match="'weight'"):
        ProductRepository(session).create("Arroz", "weight", group_id, sub_id)


def test_product_rejects_a_subgroup_from_another_group(session: Session) -> None:
    group_id, _ = _group_and_subgroup(session)
    other_group = ItemGroupRepository(session).create("Casa")
    foreign = ItemSubgroupRepository(session).create(other_group, "Móveis")

    with pytest.raises(InvalidRecordValueError, match="subgroup_id"):
        ProductRepository(session).create("Arroz", "mass", group_id, foreign)


def test_update_product_changes_every_field(session: Session) -> None:
    group_id, sub_id = _group_and_subgroup(session)
    other_sub = ItemSubgroupRepository(session).create(group_id, "Brinquedo")
    repo = ProductRepository(session)
    product_id = repo.create("Ração", "mass", group_id, sub_id)

    repo.update(product_id, "Ração seca", "volume", group_id, other_sub)

    record = repo.get(product_id)
    assert (record.name, record.unit_family, record.subgroup_id) == (
        "Ração seca", "volume", other_sub,
    )


def test_set_product_active_and_list_sorted(session: Session) -> None:
    group_id, sub_id = _group_and_subgroup(session)
    repo = ProductRepository(session)
    repo.create("zebra", "count", group_id, sub_id)
    product_id = repo.create("Abacate", "mass", group_id, sub_id)

    repo.set_active(product_id, False)

    records = repo.list_records()
    assert [r.name for r in records] == sorted([r.name for r in records], key=str.casefold)
    assert next(r for r in records if r.id == product_id).active is False


def test_product_operations_on_an_unknown_id_raise(session: Session) -> None:
    group_id, sub_id = _group_and_subgroup(session)
    repo = ProductRepository(session)

    with pytest.raises(RecordNotFoundError):
        repo.update(987_654, "X", "mass", group_id, sub_id)
    with pytest.raises(RecordNotFoundError):
        repo.set_active(987_654, True)
    assert repo.get(987_654) is None
