"""SQLAlchemy models — one file per table.

Importing this package registers every model on `Base.metadata`, which Alembic
autogenerate and `Base.metadata.create_all` rely on.
"""

from db.models.card import Card
from db.models.category import Category
from db.models.expense import Expense
from db.models.installment import Installment
from db.models.payment import Payment
from db.models.payment_method import PaymentMethod
from db.models.person import Person
from db.models.voucher import RechargeTerm, VoucherCard

__all__ = [
    "Card",
    "Category",
    "Expense",
    "Installment",
    "Payment",
    "PaymentMethod",
    "Person",
    "RechargeTerm",
    "VoucherCard",
]
