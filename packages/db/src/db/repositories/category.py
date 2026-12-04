"""CategoryRepository — persistence for the category table.

requires_debtor is stored as INTEGER 1/0 in the schema and exposed to callers
as a Python bool. The built-in category "Devem" is identified by name
(``BUILTIN_CATEGORY_NAME``): it can be neither renamed nor deactivated, and no
other category may take its name. Names are unique ignoring case and spaces.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from db.models import Category
from db.repositories.errors import (
    BuiltinCategoryError,
    DuplicateCategoryNameError,
    RecordNotFoundError,
)

BUILTIN_CATEGORY_NAME = "Devem"


@dataclass(frozen=True)
class CategoryRecord:
    """One category as stored, with its flags as bools.

    Example:
        >>> CategoryRecord(1, "Devem", True, True).is_builtin
        True
    """

    id: int
    name: str
    requires_debtor: bool
    active: bool

    @property
    def is_builtin(self) -> bool:
        return self.name == BUILTIN_CATEGORY_NAME


def _key(name: str) -> str:
    """Comparison key for names: trimmed and case-folded."""
    return name.strip().casefold()


def _to_record(category: Category) -> CategoryRecord:
    return CategoryRecord(
        id=category.id,
        name=category.name,
        requires_debtor=category.requires_debtor == 1,
        active=category.active == 1,
    )


class CategoryRepository:
    """CRUD for categories, translating the requires_debtor flag ↔ bool."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, name: str, requires_debtor: bool) -> int:
        """Insert a category and return its generated id.

        Example:
            >>> CategoryRepository(session).add(name="Devem", requires_debtor=True)
            1
        """
        category = Category(name=name, requires_debtor=1 if requires_debtor else 0)
        self._session.add(category)
        self._session.flush()
        return category.id

    def create(self, name: str) -> int:
        """Insert an active, debtor-free category named ``name`` (trimmed).

        Raises:
            DuplicateCategoryNameError: another category has this name.
        Example:
            >>> CategoryRepository(session).create("Pets")
            3
        """
        clean = name.strip()
        if self.find_id_by_name(clean) is not None:
            raise DuplicateCategoryNameError(clean)
        return self.add(name=clean, requires_debtor=False)

    def get(self, category_id: int) -> CategoryRecord | None:
        """Return the category, or None when the id is unknown."""
        category = self._session.get(Category, category_id)
        return _to_record(category) if category is not None else None

    def list_records(self) -> list[CategoryRecord]:
        """Return every category (active or not), sorted by name ignoring case."""
        records = [_to_record(c) for c in self._session.query(Category).all()]
        return sorted(records, key=lambda r: (_key(r.name), r.id))

    def find_id_by_name(self, name: str) -> int | None:
        """Return the id of the category with this name (case/space-insensitive)."""
        target = _key(name)
        for category in self._session.query(Category).all():
            if _key(category.name) == target:
                return category.id
        return None

    def rename(self, category_id: int, name: str) -> None:
        """Rename a category; the built-in cannot be renamed.

        Raises:
            RecordNotFoundError: unknown id.
            BuiltinCategoryError: the category is "Devem".
            DuplicateCategoryNameError: another category has this name.
        """
        category = self._editable(category_id, "rename")
        clean = name.strip()
        owner = self.find_id_by_name(clean)
        if owner is not None and owner != category_id:
            raise DuplicateCategoryNameError(clean)
        category.name = clean
        self._session.flush()

    def set_active(self, category_id: int, active: bool) -> None:
        """Activate or deactivate a category; the built-in stays active.

        Raises:
            RecordNotFoundError: unknown id.
            BuiltinCategoryError: the category is "Devem".
        """
        category = self._editable(category_id, "change status of")
        category.active = 1 if active else 0
        self._session.flush()

    def _editable(self, category_id: int, operation: str) -> Category:
        """Return the category row, refusing unknown ids and the built-in."""
        category = self._session.get(Category, category_id)
        if category is None:
            raise RecordNotFoundError("category", category_id)
        if category.name == BUILTIN_CATEGORY_NAME:
            raise BuiltinCategoryError(category_id, operation)
        return category

    def requires_debtor(self, category_id: int) -> bool:
        """Return whether the category requires a debtor, as a bool."""
        category = self._session.get(Category, category_id)
        if category is None:
            return False
        return category.requires_debtor == 1

    def list_all(self) -> list[tuple[int, str, bool]]:
        """Return every category as (id, name, requires_debtor) for dropdowns.

        requires_debtor is translated from the stored INTEGER 1/0 to a Python
        bool, matching the `requires_debtor` getter. Inactive categories are
        included (old expenses still need their label); use ``list_records``
        to see the active flag. Empty table yields `[]`.

        Example:
            >>> CategoryRepository(session).list_all()
            [(1, 'Mercado', False)]
        """
        return [
            (c.id, c.name, c.requires_debtor == 1)
            for c in self._session.query(Category).all()
        ]
