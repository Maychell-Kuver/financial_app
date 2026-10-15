"""Initial-data seeding for a freshly created database.

Runs exactly once — right after the database file is created on first launch —
to populate the baseline a user needs before the UI is usable: the three
non-card payment methods, the default spending categories, and the single
default person "Sueli".

Names are Portuguese (shown in the UI); the payment-method `type` uses the
English vocabulary the schema CHECK constraint enforces ('cash'/'pix'/'boleto').

Seeding is idempotent: each row is inserted only if a row with that unique name
is absent. A crash between migrate and seed could otherwise re-run this and
violate the UNIQUE constraints.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import Category, PaymentMethod, Person
from db.repositories import (
    CategoryRepository,
    PaymentMethodRepository,
    PersonRepository,
)

# (display name, schema type) — order matters: it fixes the generated ids.
_PAYMENT_METHODS: tuple[tuple[str, str], ...] = (
    ("Dinheiro", "cash"),
    ("Pix", "pix"),
    ("Boleto", "boleto"),
)

# (display name, requires a debtor) — only "Devem" splits a cost onto someone.
_CATEGORIES: tuple[tuple[str, bool], ...] = (
    ("Mercado", False),
    ("Contas fixas", False),
    ("Lazer", False),
    ("Saúde", False),
    ("Devem", True),
)

_DEFAULT_PERSON = "Sueli"


def seed_initial_data(session: Session) -> None:
    """Insert the baseline payment methods, categories, and default person.

    Idempotent — safe to call on a database that is already partially seeded.
    Flushes through the repositories but does NOT commit; the caller owns the
    transaction boundary.

    Example:
        >>> seed_initial_data(session)  # doctest: +SKIP
        >>> session.commit()            # doctest: +SKIP
    """
    _seed_payment_methods(session)
    _seed_categories(session)
    _seed_person(session, _DEFAULT_PERSON)


def _seed_payment_methods(session: Session) -> None:
    repo = PaymentMethodRepository(session)
    for name, type_ in _PAYMENT_METHODS:
        if not _exists(session, PaymentMethod, name):
            repo.add(name=name, type=type_)


def _seed_categories(session: Session) -> None:
    repo = CategoryRepository(session)
    for name, requires_debtor in _CATEGORIES:
        if not _exists(session, Category, name):
            repo.add(name=name, requires_debtor=requires_debtor)


def _seed_person(session: Session, name: str) -> None:
    if not _exists(session, Person, name):
        PersonRepository(session).add(name=name)


def _exists(session: Session, model, name: str) -> bool:
    """Return True if a row of `model` with the given unique name is present."""
    return session.scalar(select(model.id).where(model.name == name)) is not None
