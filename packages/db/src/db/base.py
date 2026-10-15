"""Declarative base for all SQLAlchemy models.

Every model inherits from `Base`. Monetary columns are INTEGER centavos and
date columns store ISO strings (TEXT), matching the schema in docs/database.md.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared declarative base so Alembic autogenerate sees one metadata."""
