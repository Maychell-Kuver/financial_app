"""CategoryRepository — persistence for the category table.

requires_debtor is stored as INTEGER 1/0 in the schema and exposed to callers
as a Python bool.
"""

from sqlalchemy.orm import Session

from db.models import Category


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

    def requires_debtor(self, category_id: int) -> bool:
        """Return whether the category requires a debtor, as a bool."""
        category = self._session.get(Category, category_id)
        if category is None:
            return False
        return category.requires_debtor == 1

    def list_all(self) -> list[tuple[int, str, bool]]:
        """Return every category as (id, name, requires_debtor) for dropdowns.

        requires_debtor is translated from the stored INTEGER 1/0 to a Python
        bool, matching the `requires_debtor` getter. Empty table yields `[]`.

        Example:
            >>> CategoryRepository(session).list_all()
            [(1, 'Mercado', False)]
        """
        return [
            (c.id, c.name, c.requires_debtor == 1)
            for c in self._session.query(Category).all()
        ]
