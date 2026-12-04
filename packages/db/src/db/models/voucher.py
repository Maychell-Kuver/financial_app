"""Vale (voucher card) models — 1:1 subtype of payment_method plus its recharge terms.

`voucher_card` ties a payment method of type 'voucher' to its owner (a member).
`voucher_recharge_term` stores the recharge amount (INTEGER centavos) and day in
force from a year/month onwards; there is one row per change, never one per month.
"""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class VoucherCard(Base):
    __tablename__ = "voucher_card"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_method_id: Mapped[int] = mapped_column(
        ForeignKey("payment_method.id"), nullable=False, unique=True
    )
    owner_person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id"), nullable=False
    )
    nickname: Mapped[str] = mapped_column(String, nullable=False)
    consider_in_tithe: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    consider_in_offering: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )


class RechargeTerm(Base):
    __tablename__ = "voucher_recharge_term"
    __table_args__ = (
        UniqueConstraint(
            "voucher_card_id",
            "valid_from_year",
            "valid_from_month",
            name="uq_voucher_term_period",
        ),
        CheckConstraint(
            "valid_from_month BETWEEN 1 AND 12", name="ck_voucher_term_month"
        ),
        CheckConstraint("amount_centavos > 0", name="ck_voucher_term_amount"),
        CheckConstraint(
            "recharge_day BETWEEN 1 AND 31", name="ck_voucher_term_day"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    voucher_card_id: Mapped[int] = mapped_column(
        ForeignKey("voucher_card.id"), nullable=False
    )
    valid_from_year: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_from_month: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_centavos: Mapped[int] = mapped_column(Integer, nullable=False)
    recharge_day: Mapped[int] = mapped_column(Integer, nullable=False)
