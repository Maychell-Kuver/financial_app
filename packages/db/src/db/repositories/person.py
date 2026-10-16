"""PersonRepository — persistence for the person table.

People have no domain dataclass in core, so this repository speaks in
primitives: add returns the generated id, get returns the name.
"""

from sqlalchemy.orm import Session

from db.models import Person


class PersonRepository:
    """CRUD for people. The Session is injected; commit is the caller's job."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, name: str) -> int:
        """Insert a person and return its generated id.

        Example:
            >>> PersonRepository(session).add(name="Sueli")
            1
        """
        person = Person(name=name)
        self._session.add(person)
        self._session.flush()
        return person.id

    def get(self, person_id: int) -> str | None:
        """Return the person's name, or None if the id does not exist."""
        person = self._session.get(Person, person_id)
        return person.name if person is not None else None

    def list_all(self) -> list[str]:
        """Return the name of every persisted person."""
        return [p.name for p in self._session.query(Person).all()]

    def list_with_ids(self) -> list[tuple[int, str]]:
        """Return every person as an (id, name) pair for UI dropdowns.

        Additive to `list_all`: the form needs the id to persist a selection,
        while callers that only display names keep using `list_all`. Empty
        table yields `[]`, never None.

        Example:
            >>> PersonRepository(session).list_with_ids()
            [(1, 'Sueli')]
        """
        return [(p.id, p.name) for p in self._session.query(Person).all()]
