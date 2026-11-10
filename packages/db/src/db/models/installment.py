"""Installment model — one row per installment of an expense.

`due_date` stores an ISO string (YYYY-MM-DD); the UI formats it as DD/MM/YYYY.
`amount` is in centavos.
`reference_month`/`reference_year` hold the competence month (the month in
which the installment is listed). When omitted on insert they default to the
month and year of `due_date`, which is the rule for non-credit expenses.
"""

from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.engine.default import DefaultExecutionContext
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


def _month_from_due_date(context: DefaultExecutionContext) -> int:
    """Default for `reference_month`: month of the `due_date` being inserted."""
    return int(context.get_current_parameters()["due_date"][5:7])


def _year_from_due_date(context: DefaultExecutionContext) -> int:
    """Default for `reference_year`: year of the `due_date` being inserted."""
    return int(context.get_current_parameters()["due_date"][0:4])


class Installment(Base):
    __tablename__ = "installment"
    __table_args__ = (
        Index("idx_installment_reference", "reference_year", "reference_month"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    expense_id: Mapped[int] = mapped_column(
        ForeignKey("expense.id"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    due_date: Mapped[str] = mapped_column(String, nullable=False)
    reference_month: Mapped[int] = mapped_column(
        Integer, nullable=False, default=_month_from_due_date
    )
    reference_year: Mapped[int] = mapped_column(
        Integer, nullable=False, default=_year_from_due_date
    )
