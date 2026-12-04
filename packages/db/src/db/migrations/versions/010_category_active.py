"""Category active flag — lets the user deactivate a category without deleting it.

Deactivated categories stay in the table (old expenses and reports keep their
label) but are no longer offered for new expenses. Existing rows stay active
through ``server_default 1``. Downgrade drops the column; deactivation state is
lost (accepted), data and links are kept.

Revision ID: 010
Revises: 009
Create Date: 2026-12-04

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "010"
down_revision: Union[str, None] = "009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMN = "active"


def _ensure_column_absent() -> None:
    """Fail loudly if the column already exists (a silent add would hide drift)."""
    inspector = sa.inspect(op.get_bind())
    existing = {col["name"] for col in inspector.get_columns("category")}
    if COLUMN in existing:
        raise RuntimeError(f"category already has column {COLUMN!r}; expected none")


def upgrade() -> None:
    _ensure_column_absent()
    op.add_column(
        "category",
        sa.Column(
            COLUMN, sa.Integer(), nullable=False, server_default=sa.text("1")
        ),
    )


def downgrade() -> None:
    with op.batch_alter_table("category") as batch:
        batch.drop_column(COLUMN)
