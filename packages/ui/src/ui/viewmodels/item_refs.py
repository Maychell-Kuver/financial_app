"""Typed catalog names to ids, creating whatever is missing (no Qt).

The items window lets the user type the product, group and subgroup of an item.
A name that matches a stored one (ignoring case and accents) is reused; a
missing one is created. Everything runs on the caller's session, so the
caller's unit of work makes the whole resolution all-or-nothing.
"""

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.orm import Session

from core.services.names import normalize_name
from core.services.units import unit_family
from db.repositories import ItemGroupRepository, ItemSubgroupRepository, ProductRepository

_KIND_SUBJECT: dict[str, str] = {
    "group": "O grupo",
    "subgroup": "O subgrupo",
    "product": "O produto",
}


@dataclass(frozen=True)
class ItemNames:
    """What the user typed for one item; names are already trimmed and non-empty.

    Example:
        >>> ItemNames(product="Arroz", group="Dieta", subgroup="Carboidrato", unit="KG")
    """

    product: str
    group: str
    subgroup: str
    unit: str


@dataclass(frozen=True)
class ItemRefs:
    """The catalog ids of one item. Example: ``ItemRefs(7, 1, 3)``."""

    product_id: int
    group_id: int
    subgroup_id: int


class ItemRefsError(Exception):
    """A typed name cannot be used (inactive record, unknown unit); pt-BR message."""


class _NamedRecord(Protocol):
    @property
    def id(self) -> int: ...
    @property
    def name(self) -> str: ...
    @property
    def active(self) -> bool: ...


def _find_usable[R: _NamedRecord](records: list[R], name: str, kind: str) -> R | None:
    """The record named ``name`` (case/accent-insensitive); refuse an inactive one."""
    key = normalize_name(name)
    match = next((r for r in records if normalize_name(r.name) == key), None)
    if match is not None and not match.active:
        raise ItemRefsError(
            f"{_KIND_SUBJECT[kind]} '{match.name}' está inativo."
            " Reative-o na tela Itens para usá-lo."
        )
    return match


def _resolve_group(session: Session, name: str) -> int:
    repository = ItemGroupRepository(session)
    found = _find_usable(repository.list_records(), name, "group")
    return found.id if found is not None else repository.create(name)


def _resolve_subgroup(session: Session, group_id: int, name: str) -> int:
    """Only the subgroups of ``group_id`` count: a name is unique per group."""
    repository = ItemSubgroupRepository(session)
    found = _find_usable(repository.list_records(group_id), name, "subgroup")
    return found.id if found is not None else repository.create(group_id, name)


def _family_of(unit: str) -> str:
    try:
        return unit_family(unit)
    except ValueError as exc:
        raise ItemRefsError(str(exc)) from exc


def _resolve_product(session: Session, names: ItemNames, group_id: int, subgroup_id: int) -> int:
    """Reuse the product, or create it with the unit's family and the typed defaults."""
    repository = ProductRepository(session)
    found = _find_usable(repository.list_records(), names.product, "product")
    if found is not None:
        return found.id
    return repository.create(names.product, _family_of(names.unit), group_id, subgroup_id)


def resolve_item_names(session: Session, names: ItemNames) -> ItemRefs:
    """Resolve or create group, subgroup and product, in that order.

    Raises ``ItemRefsError`` for an inactive name or an unknown unit; the
    caller's unit of work then rolls back anything created before it.

    Example:
        >>> resolve_item_names(session, ItemNames("Ração", "Pets", "Filhote", "KG"))
        ItemRefs(product_id=5, group_id=4, subgroup_id=9)
    """
    group_id = _resolve_group(session, names.group)
    subgroup_id = _resolve_subgroup(session, group_id, names.subgroup)
    product_id = _resolve_product(session, names, group_id, subgroup_id)
    return ItemRefs(product_id, group_id, subgroup_id)
