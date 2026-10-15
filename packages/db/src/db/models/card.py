"""Card model — 1:1 subtype of payment_method.

One row per physical card. Closing and due day columns live here exclusively,
never on payment_method (supertype/subtype pattern).
"""

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Card(Base):
    __tablename__ = "card"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_method_id: Mapped[int] = mapped_column(
        ForeignKey("payment_method.id"), nullable=False, unique=True
    )
    nickname: Mapped[str] = mapped_column(String, nullable=False)
    bank: Mapped[str] = mapped_column(String, nullable=False)
    closing_day: Mapped[int] = mapped_column(Integer, nullable=False)
    due_day: Mapped[int] = mapped_column(Integer, nullable=False)
