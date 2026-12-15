"""Repositories of the item catalog: groups, subgroups and products.

Groups and subgroups classify the items of a detailed purchase (Dieta > Carne);
products are what gets bought. Names are unique ignoring case and surrounding
spaces (a subgroup name only inside its group). Nothing is ever deleted: rows
are deactivated, so old items keep their labels.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from db.models import ItemGroup, ItemSubgroup, Product
from db.repositories.errors import (
    DuplicateItemNameError,
    InvalidRecordValueError,
    RecordNotFoundError,
)

UNIT_FAMILIES: tuple[str, ...] = ("mass", "volume", "count")


@dataclass(frozen=True)
class ItemGroupRecord:
    """One group as stored. Example: ``ItemGroupRecord(1, "Dieta", True)``."""

    id: int
    name: str
    active: bool


@dataclass(frozen=True)
class ItemSubgroupRecord:
    """One subgroup as stored. Example: ``ItemSubgroupRecord(2, 1, "Carne", True)``."""

    id: int
    group_id: int
    name: str
    active: bool


@dataclass(frozen=True)
class ProductRecord:
    """One product as stored, with its default group and subgroup."""

    id: int
    name: str
    unit_family: str
    group_id: int
    subgroup_id: int
    active: bool


def _key(name: str) -> str:
    """Comparison key for names: trimmed and case-folded."""
    return name.strip().casefold()


def _group_record(row: ItemGroup) -> ItemGroupRecord:
    return ItemGroupRecord(row.id, row.name, row.active == 1)


def _subgroup_record(row: ItemSubgroup) -> ItemSubgroupRecord:
    return ItemSubgroupRecord(row.id, row.group_id, row.name, row.active == 1)


def _product_record(row: Product) -> ProductRecord:
    return ProductRecord(
        row.id, row.name, row.unit_family, row.group_id, row.subgroup_id, row.active == 1
    )


class ItemGroupRepository:
    """CRUD for item groups (no delete)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, name: str) -> int:
        """Insert an active group named ``name`` (trimmed) and return its id.

        Raises:
            DuplicateItemNameError: another group has this name.
        Example:
            >>> ItemGroupRepository(session).create("Pets")
            4
        """
        clean = name.strip()
        self._ensure_free(clean, None)
        group = ItemGroup(name=clean)
        self._session.add(group)
        self._session.flush()
        return group.id

    def get(self, group_id: int) -> ItemGroupRecord | None:
        """Return the group, or None when the id is unknown."""
        row = self._session.get(ItemGroup, group_id)
        return _group_record(row) if row is not None else None

    def list_records(self) -> list[ItemGroupRecord]:
        """Every group (active or not), sorted by name ignoring case."""
        records = [_group_record(r) for r in self._session.query(ItemGroup).all()]
        return sorted(records, key=lambda r: (_key(r.name), r.id))

    def rename(self, group_id: int, name: str) -> None:
        """Rename a group.

        Raises:
            RecordNotFoundError: unknown id.
            DuplicateItemNameError: another group has this name.
        """
        row = self._require(group_id)
        clean = name.strip()
        self._ensure_free(clean, group_id)
        row.name = clean
        self._session.flush()

    def set_active(self, group_id: int, active: bool) -> None:
        """Activate or deactivate a group.

        Raises:
            RecordNotFoundError: unknown id.
        """
        self._require(group_id).active = 1 if active else 0
        self._session.flush()

    def _require(self, group_id: int) -> ItemGroup:
        row = self._session.get(ItemGroup, group_id)
        if row is None:
            raise RecordNotFoundError("item group", group_id)
        return row

    def _ensure_free(self, name: str, editing_id: int | None) -> None:
        for row in self._session.query(ItemGroup).all():
            if _key(row.name) == _key(name) and row.id != editing_id:
                raise DuplicateItemNameError("group", name)


class ItemSubgroupRepository:
    """CRUD for item subgroups (no delete)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, group_id: int, name: str) -> int:
        """Insert an active subgroup in ``group_id`` and return its id.

        Raises:
            RecordNotFoundError: unknown group.
            DuplicateItemNameError: the group already has this name.
        Example:
            >>> ItemSubgroupRepository(session).create(1, "Carne")
            5
        """
        if self._session.get(ItemGroup, group_id) is None:
            raise RecordNotFoundError("item group", group_id)
        clean = name.strip()
        self._ensure_free(group_id, clean, None)
        row = ItemSubgroup(group_id=group_id, name=clean)
        self._session.add(row)
        self._session.flush()
        return row.id

    def get(self, subgroup_id: int) -> ItemSubgroupRecord | None:
        """Return the subgroup, or None when the id is unknown."""
        row = self._session.get(ItemSubgroup, subgroup_id)
        return _subgroup_record(row) if row is not None else None

    def list_records(self, group_id: int | None = None) -> list[ItemSubgroupRecord]:
        """Subgroups (of one group, or all), sorted by name ignoring case."""
        query = self._session.query(ItemSubgroup)
        if group_id is not None:
            query = query.filter(ItemSubgroup.group_id == group_id)
        records = [_subgroup_record(r) for r in query.all()]
        return sorted(records, key=lambda r: (_key(r.name), r.id))

    def rename(self, subgroup_id: int, name: str) -> None:
        """Rename a subgroup inside its group.

        Raises:
            RecordNotFoundError: unknown id.
            DuplicateItemNameError: its group already has this name.
        """
        row = self._require(subgroup_id)
        clean = name.strip()
        self._ensure_free(row.group_id, clean, subgroup_id)
        row.name = clean
        self._session.flush()

    def set_active(self, subgroup_id: int, active: bool) -> None:
        """Activate or deactivate a subgroup.

        Raises:
            RecordNotFoundError: unknown id.
        """
        self._require(subgroup_id).active = 1 if active else 0
        self._session.flush()

    def _require(self, subgroup_id: int) -> ItemSubgroup:
        row = self._session.get(ItemSubgroup, subgroup_id)
        if row is None:
            raise RecordNotFoundError("item subgroup", subgroup_id)
        return row

    def _ensure_free(self, group_id: int, name: str, editing_id: int | None) -> None:
        siblings = self._session.query(ItemSubgroup).filter_by(group_id=group_id).all()
        for row in siblings:
            if _key(row.name) == _key(name) and row.id != editing_id:
                raise DuplicateItemNameError("subgroup", name)


class ProductRepository:
    """CRUD for products (no delete)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self, name: str, unit_family: str, group_id: int, subgroup_id: int
    ) -> int:
        """Insert an active product and return its id.

        Raises:
            DuplicateItemNameError: another product has this name.
            InvalidRecordValueError: unknown unit family, or a subgroup that is
                not in ``group_id``.
            RecordNotFoundError: unknown group or subgroup.
        Example:
            >>> ProductRepository(session).create("Arroz", "mass", 1, 3)
            1
        """
        clean = name.strip()
        self._ensure_free(clean, None)
        self._validate(unit_family, group_id, subgroup_id)
        row = Product(
            name=clean, unit_family=unit_family, group_id=group_id, subgroup_id=subgroup_id
        )
        self._session.add(row)
        self._session.flush()
        return row.id

    def get(self, product_id: int) -> ProductRecord | None:
        """Return the product, or None when the id is unknown."""
        row = self._session.get(Product, product_id)
        return _product_record(row) if row is not None else None

    def list_records(self) -> list[ProductRecord]:
        """Every product (active or not), sorted by name ignoring case."""
        records = [_product_record(r) for r in self._session.query(Product).all()]
        return sorted(records, key=lambda r: (_key(r.name), r.id))

    def update(
        self, product_id: int, name: str, unit_family: str, group_id: int, subgroup_id: int
    ) -> None:
        """Rewrite every editable field of a product.

        Raises:
            RecordNotFoundError: unknown product, group or subgroup.
            DuplicateItemNameError: another product has this name.
            InvalidRecordValueError: unknown unit family or mismatched subgroup.
        """
        row = self._require(product_id)
        clean = name.strip()
        self._ensure_free(clean, product_id)
        self._validate(unit_family, group_id, subgroup_id)
        row.name, row.unit_family = clean, unit_family
        row.group_id, row.subgroup_id = group_id, subgroup_id
        self._session.flush()

    def set_active(self, product_id: int, active: bool) -> None:
        """Activate or deactivate a product.

        Raises:
            RecordNotFoundError: unknown id.
        """
        self._require(product_id).active = 1 if active else 0
        self._session.flush()

    def _require(self, product_id: int) -> Product:
        row = self._session.get(Product, product_id)
        if row is None:
            raise RecordNotFoundError("product", product_id)
        return row

    def _ensure_free(self, name: str, editing_id: int | None) -> None:
        for row in self._session.query(Product).all():
            if _key(row.name) == _key(name) and row.id != editing_id:
                raise DuplicateItemNameError("product", name)

    def _validate(self, unit_family: str, group_id: int, subgroup_id: int) -> None:
        if unit_family not in UNIT_FAMILIES:
            raise InvalidRecordValueError(
                "unit_family", unit_family, f"one of {', '.join(UNIT_FAMILIES)}"
            )
        if self._session.get(ItemGroup, group_id) is None:
            raise RecordNotFoundError("item group", group_id)
        subgroup = self._session.get(ItemSubgroup, subgroup_id)
        if subgroup is None:
            raise RecordNotFoundError("item subgroup", subgroup_id)
        if subgroup.group_id != group_id:
            raise InvalidRecordValueError(
                "subgroup_id", subgroup_id, f"a subgroup of group {group_id}"
            )
