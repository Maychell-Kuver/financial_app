"""Fresh-state owner/debtor checks run by ExpenseFormViewModel.save.

The dialog combos may be stale (a person can be deactivated or retyped after the
dialog opened), so ``save`` re-reads the active members/debtors from the
database inside the same session it will write with (person-registration
Req 7.5, 7.7, Property 17).
"""

from sqlalchemy.orm import Session

from core.domain import PersonType

from db.repositories import CategoryRepository, PersonRepository

from ui.dto import ExpenseDraft


def _active_ids(session: Session, person_type: PersonType) -> set[int]:
    """Return the ids of active people of one type, read from the database now."""
    people = PersonRepository(session).list_active_by_type(person_type)
    return {p.id for p in people if p.id is not None}


def _owner_error(session: Session, draft: ExpenseDraft) -> str | None:
    """Reject an owner that is not an active member, naming its id."""
    if draft.person_id in _active_ids(session, PersonType.MEMBER):
        return None
    return (
        f"Dono inválido: {draft.person_id}."
        " Selecione um membro ativo como dono do gasto."
    )


def _split_debtor_errors(session: Session, draft: ExpenseDraft) -> list[str]:
    """Reject every split debtor id that is not an active debtor, naming each."""
    active = _active_ids(session, PersonType.DEBTOR)
    return [
        f"Devedor inválido: {debtor_id}."
        " Selecione apenas devedores ativos na divisão."
        for debtor_id in draft.split_debtor_ids
        if debtor_id not in active
    ]


def _debtor_error(session: Session, draft: ExpenseDraft) -> str | None:
    """Reject a debtor that is not an active debtor when the category needs one."""
    # A split draft keeps debtor_id=None: its debtors travel in split_debtor_ids
    # and are validated one by one in _split_debtor_errors.
    if draft.split:
        return None
    if not CategoryRepository(session).requires_debtor(draft.category_id):
        return None
    if draft.debtor_id in _active_ids(session, PersonType.DEBTOR):
        return None
    return (
        f"Devedor inválido: {draft.debtor_id}."
        " Selecione um devedor ativo para esta categoria."
    )


def check_people(session: Session, draft: ExpenseDraft) -> list[str]:
    """Return pt-BR errors for an invalid owner and/or debtor; empty means valid.

    Example:
        >>> check_people(session, draft)
        ['Dono inválido: 7. Selecione um membro ativo como dono do gasto.']
    """
    errors = (_owner_error(session, draft), _debtor_error(session, draft))
    found = [error for error in errors if error is not None]
    if draft.split:
        found.extend(_split_debtor_errors(session, draft))
    return found
