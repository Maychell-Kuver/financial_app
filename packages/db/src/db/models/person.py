"""Person model — people involved in expenses (owner or debtor).

Mirrors migration 005: server defaults and the ck_person_type CHECK are kept
here so metadata-created test databases behave like migrated ones. Money is
INTEGER centavos; flags are INTEGER 0/1. Tithe, offering and net salary are
calculated on demand and never stored.
"""

from sqlalchemy import CheckConstraint, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Person(Base):
    __tablename__ = "person"
    __table_args__ = (
        CheckConstraint("type IN ('member','debtor')", name="ck_person_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    type: Mapped[str] = mapped_column(
        String, nullable=False, server_default=text("'member'")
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
