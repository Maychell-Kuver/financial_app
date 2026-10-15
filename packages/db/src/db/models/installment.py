"""Installment model — one row per installment of an expense.

`due_date` stores an ISO string (YYYY-MM-DD); the UI formats it as DD/MM/YYYY.
`amount` is in centavos.
"""

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Installment(Base):
    __tablename__ = "installment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    expense_id: Mapped[int] = mapped_column(
        ForeignKey("expense.id"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    due_date: Mapped[str] = mapped_column(String, nullable=False)
