"""Expense model — the central record: each purchase or bill.

`total_amount` holds the value of THE PART (in splits among N people), in
centavos. `modality` is 'credit' | 'debit' for cards, NULL otherwise.
"""

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Expense(Base):
    __tablename__ = "expense"
    __table_args__ = (
        CheckConstraint("ref_month BETWEEN 1 AND 12", name="ck_expense_ref_month"),
        CheckConstraint(
            "modality IN ('credit', 'debit')", name="ck_expense_modality"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recurrence_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    total_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    purchase_date: Mapped[str | None] = mapped_column(String, nullable=True)
    ref_month: Mapped[int] = mapped_column(Integer, nullable=False)
    ref_year: Mapped[int] = mapped_column(Integer, nullable=False)
    person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id"), nullable=False
    )
    debtor_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id"), nullable=True
    )
    # Who the user owes (a person_debt expense); NULL for every other expense.
    creditor_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id"), nullable=True
    )
    category_id: Mapped[int] = mapped_column(
        ForeignKey("category.id"), nullable=False
    )
    payment_method_id: Mapped[int] = mapped_column(
        ForeignKey("payment_method.id"), nullable=False
    )
    modality: Mapped[str | None] = mapped_column(String, nullable=True)
    total_installments: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="1"
    )
