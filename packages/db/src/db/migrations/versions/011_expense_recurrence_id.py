"""Expense recurrence_id — links the monthly expenses of one recurring purchase.

The column is nullable and no data is touched: expenses saved before this
revision keep ``NULL`` and behave like single expenses when deleted. Downgrade
drops the index and the column; the link is lost (accepted), data is kept.

Revision ID: 011
Revises: 010
Create Date: 2026-12-06

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "011"
down_revision: Union[str, None] = "010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMN = "recurrence_id"
INDEX = "idx_expense_recurrence"


def _ensure_column_absent() -> None:
    """Fail loudly if the column already exists (a silent add would hide drift)."""
    inspector = sa.inspect(op.get_bind())
    existing = {col["name"] for col in inspector.get_columns("expense")}
    if COLUMN in existing:
        raise RuntimeError(f"expense already has column {COLUMN!r}; expected none")


def upgrade() -> None:
    _ensure_column_absent()
    op.add_column("expense", sa.Column(COLUMN, sa.Integer(), nullable=True))
    op.create_index(INDEX, "expense", [COLUMN])


def downgrade() -> None:
    op.drop_index(INDEX, table_name="expense")
    with op.batch_alter_table("expense") as batch:
        batch.drop_column(COLUMN)
