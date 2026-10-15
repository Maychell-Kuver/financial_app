"""SQLite repositories — persistence boundary between core.domain and the DB.

Each repository takes a Session via its constructor and translates between the
pure core.domain dataclasses and the db.models ORM objects. The core never
imports SQLAlchemy; this package is the only place the two sides meet.
"""

from db.repositories.card import CardRepository
from db.repositories.category import CategoryRepository
from db.repositories.expense import ExpenseRepository
from db.repositories.installment import InstallmentRepository
from db.repositories.payment import PaymentRepository
from db.repositories.payment_method import PaymentMethodRepository
from db.repositories.person import PersonRepository

__all__ = [
    "CardRepository",
    "CategoryRepository",
    "ExpenseRepository",
    "InstallmentRepository",
    "PaymentRepository",
    "PaymentMethodRepository",
    "PersonRepository",
]
