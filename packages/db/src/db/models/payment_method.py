"""PaymentMethod model — how an expense is paid.

`type` is one of: 'cash' | 'pix' | 'boleto' | 'card' | 'voucher' | 'person_debt'. A card is a 1:1
subtype stored in the `card` table and a Vale in `voucher_card` — subtype-specific
columns never live here.
"""

from sqlalchemy import CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base

PAYMENT_METHOD_TYPES = ("cash", "pix", "boleto", "card", "voucher", "person_debt")


class PaymentMethod(Base):
    __tablename__ = "payment_method"
    __table_args__ = (
        CheckConstraint(
            "type IN ('cash', 'pix', 'boleto', 'card', 'voucher', 'person_debt')",
            name="ck_payment_method_type",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    type: Mapped[str] = mapped_column(String, nullable=False)
