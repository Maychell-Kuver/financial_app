"""PersonRepository - persistence for the person table.

Legacy methods (add/get/list_all/list_with_ids) speak in primitives and stay
unchanged (Req 1.10); the *_person methods speak in core.domain.Person.
"""

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from core.domain import Person as DomainPerson

from db.models import Person
from db.repositories._mappers import model_to_person, person_to_model
from db.repositories.errors import InvalidRecordValueError, RecordNotFoundError

_ROLES_EXPECTED: str = (
    "at least one of can_own, can_be_debtor, can_be_creditor set to true"
)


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

    def add_person(self, person: DomainPerson) -> int:
        """Insert a full Person and return its generated id.

        Raises:
            InvalidRecordValueError: no role is set (violates ck_person_has_role).
        """
        model = person_to_model(person)
        self._session.add(model)
        self._flush_translating_check(person)
        return model.id

    def update_person(self, person: DomainPerson) -> None:
        """Overwrite every editable field of an existing person.

        Raises:
            RecordNotFoundError: person.id is None or does not exist.
            InvalidRecordValueError: no role is set (violates the CHECK).
        """
        model = self._require_model(person.id)
        values = person_to_model(person)
        for field in _EDITABLE_FIELDS:
            setattr(model, field, getattr(values, field))
        self._flush_translating_check(person)

    def get_person(self, person_id: int) -> DomainPerson | None:
        """Return the full Person, or None if the id does not exist."""
        model = self._session.get(Person, person_id)
        return model_to_person(model) if model is not None else None

    def list_people(self) -> list[DomainPerson]:
        """Return every person (active or not), ordered by name."""
        models = self._session.query(Person).order_by(Person.name, Person.id).all()
        return [model_to_person(m) for m in models]

    def list_active_owners(self) -> list[DomainPerson]:
        """Return active people who can own expenses, ordered by name."""
        return self._list_active_where(Person.can_own == 1)

    def list_active_debtors(self) -> list[DomainPerson]:
        """Return active people who can be debtors, ordered by name.

        A person with both roles is listed here and in `list_active_owners`.
        """
        return self._list_active_where(Person.can_be_debtor == 1)

    def list_active_creditors(self) -> list[DomainPerson]:
        """Return active people who can be creditors (someone the user owes).

        Ordered by name; a person may also own or be a debtor.
        """
        return self._list_active_where(Person.can_be_creditor == 1)

    def set_active(self, person_id: int, active: bool) -> None:
        """Toggle only the active flag.

        Raises:
            RecordNotFoundError: no person has this id.
        """
        self._require_model(person_id).active = int(active)
        self._session.flush()

    def name_exists(self, name: str, exclude_id: int | None = None) -> bool:
        """Case-insensitive name check, optionally ignoring one person id."""
        query = self._session.query(Person.id).filter(
            func.lower(Person.name) == name.lower()
        )
        if exclude_id is not None:
            query = query.filter(Person.id != exclude_id)
        return query.first() is not None

    def _require_model(self, person_id: int | None) -> Person:
        """Fetch the ORM row or raise RecordNotFoundError (None id included)."""
        model = self._session.get(Person, person_id) if person_id is not None else None
        if model is None:
            raise RecordNotFoundError("person", person_id)
        return model

    def _list_active_where(self, role_filter: ColumnElement[bool]) -> list[DomainPerson]:
        """Return active people matching one role filter, ordered by name."""
        models = (
            self._session.query(Person)
            .filter(role_filter, Person.active == 1)
            .order_by(Person.name, Person.id)
            .all()
        )
        return [model_to_person(m) for m in models]

    def _flush_translating_check(self, person: DomainPerson) -> None:
        """Flush, turning a CHECK violation into InvalidRecordValueError."""
        try:
            self._session.flush()
        except IntegrityError as exc:
            if "CHECK" not in str(exc.orig).upper():
                raise
            roles = (person.can_own, person.can_be_debtor, person.can_be_creditor)
            raise InvalidRecordValueError("roles", roles, _ROLES_EXPECTED) from exc


_EDITABLE_FIELDS: tuple[str, ...] = (
    "name",
    "can_own",
    "can_be_debtor",
    "can_be_creditor",
    "payment_info",
    "gross_salary",
    "salary_deductions",
    "is_tither",
    "is_offerer",
    "offering_percent",
    "active",
)
