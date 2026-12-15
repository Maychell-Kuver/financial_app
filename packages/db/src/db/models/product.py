"""Product model — the catalog of things bought ("Arroz", "Guisado de acém").

``unit_family`` is 'mass' (KG/G), 'volume' (L/ML) or 'count' (UN): it limits the
units an item of this product may use. ``group_id``/``subgroup_id`` are the
defaults a new item of the product starts with.
"""

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Product(Base):
    __tablename__ = "product"
    __table_args__ = (
        CheckConstraint(
            "unit_family IN ('mass', 'volume', 'count')", name="ck_product_unit_family"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    unit_family: Mapped[str] = mapped_column(String, nullable=False)
    group_id: Mapped[int] = mapped_column(ForeignKey("item_group.id"), nullable=False)
    subgroup_id: Mapped[int] = mapped_column(
        ForeignKey("item_subgroup.id"), nullable=False
    )
    active: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
