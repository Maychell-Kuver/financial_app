"""SQLite repositories — persistence boundary between core.domain and the DB.

Each repository takes a Session via its constructor and translates between the
pure core.domain dataclasses and the db.models ORM objects. The core never
imports SQLAlchemy; this package is the only place the two sides meet.
"""

from db.repositories.card import CARD_DAY_MAX, CARD_DAY_MIN, CardRepository
from db.repositories.category import (
    BUILTIN_CATEGORY_NAME,
    CategoryRecord,
    CategoryRepository,
)
from db.repositories.errors import (
    BuiltinCategoryError,
    DuplicateCategoryNameError,
    DuplicatePaymentMethodNameError,
    InvalidRecordValueError,
    PaymentMethodInUseError,
    RecordNotFoundError,
)
from db.repositories.expense import ExpenseRepository
from db.repositories.installment import InstallmentRepository
from db.repositories.payment import PaymentRepository
from db.repositories.payment_method import (
    PAYMENT_METHOD_NAME_MAX_LENGTH,
    PaymentMethodRepository,
)
from db.repositories.person import PersonRepository
from db.repositories.recharge_term import RechargeTermRepository
from db.repositories.voucher_card import VoucherCardRepository

__all__ = [
    "BUILTIN_CATEGORY_NAME",
    "CARD_DAY_MAX",
    "CARD_DAY_MIN",
    "PAYMENT_METHOD_NAME_MAX_LENGTH",
    "BuiltinCategoryError",
    "CardRepository",
    "CategoryRecord",
    "CategoryRepository",
    "DuplicateCategoryNameError",
    "DuplicatePaymentMethodNameError",
    "ExpenseRepository",
    "InstallmentRepository",
    "InvalidRecordValueError",
    "PaymentRepository",
    "PaymentMethodInUseError",
    "PaymentMethodRepository",
    "PersonRepository",
    "RechargeTermRepository",
    "RecordNotFoundError",
    "VoucherCardRepository",
]
