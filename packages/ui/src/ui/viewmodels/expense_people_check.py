"""Fresh-state owner/debtor checks run by ExpenseFormViewModel.save.

The dialog combos may be stale (a person can be deactivated or retyped after the
dialog opened), so ``save`` re-reads the active members/debtors from the
database inside the same session it will write with (person-registration
Req 7.5, 7.7, Property 17). A person may hold both roles (`can_own` and
`can_be_debtor`), but never be owner and debtor of the same expense.
"""

from sqlalchemy.orm import Session

from core.domain import Person

from db.repositories import CategoryRepository, PersonRepository

from ui.dto import ExpenseDraft


def _ids_of(people: list[Person]) -> set[int]:
    return {p.id for p in people if p.id is not None}


def _active_owner_ids(session: Session) -> set[int]:
    """Return the ids of active people who can own, read from the database now."""
    return _ids_of(PersonRepository(session).list_active_owners())


def _active_debtor_ids(session: Session) -> set[int]:
    """Return the ids of active people who can be debtors, read from the database now."""
    return _ids_of(PersonRepository(session).list_active_debtors())


def _owner_error(session: Session, draft: ExpenseDraft) -> str | None:
    """Reject an owner that cannot own (or is inactive), naming its id."""
    if draft.person_id in _active_owner_ids(session):
        return None
    return (
        f"Dono inválido: {draft.person_id}."
        " Selecione um membro ativo como dono do gasto."
    )


def _creditor_errors(session: Session, draft: ExpenseDraft) -> list[str]:
    """For a debt to a person: the creditor must be active and not the owner.

    Example:
        >>> _creditor_errors(session, draft)  # creditor 3 is also owner 3
        ['Dono e credor não podem ser a mesma pessoa: 3.']
    """
    if draft.payment_method_type != "person_debt":
        return []
    active = _ids_of(PersonRepository(session).list_active_creditors())
    if draft.creditor_id not in active:
        return [
            f"Credor inválido: {draft.creditor_id}."
            " Selecione um credor ativo para esta dívida."
        ]
    if draft.creditor_id == draft.person_id:
        return [f"Dono e credor não podem ser a mesma pessoa: {draft.person_id}."]
    return []


def _split_debtor_errors(session: Session, draft: ExpenseDraft) -> list[str]:
    """Reject every split debtor id that is not an active debtor, naming each."""
    active = _active_debtor_ids(session)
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
    if draft.debtor_id in _active_debtor_ids(session):
        return None
    return (
        f"Devedor inválido: {draft.debtor_id}."
        " Selecione um devedor ativo para esta categoria."
    )


def _same_person_errors(session: Session, draft: ExpenseDraft) -> list[str]:
    """Reject the owner also acting as debtor (single debtor or split), naming its id.

    Example:
        >>> _same_person_errors(session, draft)  # owner 3 is also debtor 3
        ['Dono e devedor não podem ser a mesma pessoa: 3.']
    """
    if draft.split:
        clashes = draft.person_id in draft.split_debtor_ids
    else:
        needs_debtor = CategoryRepository(session).requires_debtor(draft.category_id)
        clashes = needs_debtor and draft.debtor_id == draft.person_id
    if not clashes:
        return []
    return [
        f"Dono e devedor não podem ser a mesma pessoa: {draft.person_id}."
    ]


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
    found.extend(_same_person_errors(session, draft))
    found.extend(_creditor_errors(session, draft))
    return found
