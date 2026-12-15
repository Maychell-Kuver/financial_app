"""ItemGroup model — the top level of the item classification (e.g. "Dieta").

Groups classify the ITEMS of a detailed purchase. They are unrelated to the
expense ``category`` (a note can be "Mercado" while its items are "Dieta").
Nothing is deleted: ``active`` 0 only hides a group from new items.
"""

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class ItemGroup(Base):
    __tablename__ = "item_group"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    active: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
