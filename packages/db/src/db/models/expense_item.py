"""ExpenseItem model — one line of a detailed purchase.

``quantity_base`` is in the base unit (g, ml, un); ``amount`` is the centavos
paid for the whole line. A rateio part may receive a piece of an item with no
quantity, so quantity and amount are only required to be >= 0 here; the form
rules demand > 0 on what the user types.
"""

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class ExpenseItem(Base):
    __tablename__ = "expense_item"
    __table_args__ = (
        CheckConstraint("quantity_base >= 0", name="ck_expense_item_quantity"),
        CheckConstraint("amount >= 0", name="ck_expense_item_amount"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    expense_id: Mapped[int] = mapped_column(ForeignKey("expense.id"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("product.id"), nullable=False)
    quantity_base: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_input: Mapped[str] = mapped_column(String, nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    group_id: Mapped[int] = mapped_column(ForeignKey("item_group.id"), nullable=False)
    subgroup_id: Mapped[int] = mapped_column(
        ForeignKey("item_subgroup.id"), nullable=False
    )
