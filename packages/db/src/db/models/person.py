"""Person model — people involved in expenses (owner or debtor).

Mirrors migrations 005, 009 and 013: server defaults and the ck_person_has_role CHECK
are kept here so metadata-created test databases behave like migrated ones. Money is
INTEGER centavos; flags (including the can_own / can_be_debtor roles) are INTEGER
0/1. Tithe, offering and net salary are calculated on demand and never stored.
"""

from sqlalchemy import CheckConstraint, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Person(Base):
    __tablename__ = "person"
    __table_args__ = (
        CheckConstraint(
            "can_own = 1 OR can_be_debtor = 1 OR can_be_creditor = 1",
            name="ck_person_has_role",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    can_own: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1")
    )
    can_be_debtor: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    can_be_creditor: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    # Free text: how the user pays this creditor ("Pix para CPF: ...").
    payment_info: Mapped[str] = mapped_column(
        String, nullable=False, server_default=text("''")
    )
    gross_salary: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    salary_deductions: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    is_tither: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    is_offerer: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    offering_percent: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    active: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1")
    )
