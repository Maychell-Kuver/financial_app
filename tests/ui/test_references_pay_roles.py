"""PersonRef carries the tither/offerer roles so the Vale form can show its questions."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import reset_person_tables, seed_person
from ui.dto import PersonRef
from ui.viewmodels.references import ReferenceDataViewModel

SessionFactory = sessionmaker[Session]


def test_person_ref_roles_default_to_false() -> None:
    ref = PersonRef(id=1, name="Ana")

    assert (ref.is_tither, ref.is_offerer) == (False, False)


def test_owners_expose_each_member_roles(session_factory: SessionFactory) -> None:
    reset_person_tables(session_factory)
    both = seed_person(session_factory, "Ambos", is_tither=True, is_offerer=True,
                       offering_percent=5)
    tither = seed_person(session_factory, "Dizimista", is_tither=True)
    plain = seed_person(session_factory, "Comum")
    session = session_factory()
    try:
        owners = ReferenceDataViewModel(session).owners()
    finally:
        session.close()

    by_id = {o.id: (o.is_tither, o.is_offerer) for o in owners}
    assert by_id == {both: (True, True), tither: (True, False), plain: (False, False)}
