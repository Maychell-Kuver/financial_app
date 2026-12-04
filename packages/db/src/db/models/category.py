"""Category model — expense categories.

`requires_debtor` signals that the category needs a debtor; the UI shows the
field and the service layer validates it. Stored as INTEGER (0/1) to match the
SQLite schema in docs/database.md.
"""

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Category(Base):
    __tablename__ = "category"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    requires_debtor: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    # 0 hides the category from new expenses; old expenses keep their label.
    active: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
