"""ItemSubgroup model — the second level of the item classification ("Carne").

A subgroup belongs to one group; its name is unique inside that group, so two
groups may both have an "Outros".
"""

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class ItemSubgroup(Base):
    __tablename__ = "item_subgroup"
    __table_args__ = (
        UniqueConstraint("group_id", "name", name="uq_item_subgroup_group_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("item_group.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    active: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
