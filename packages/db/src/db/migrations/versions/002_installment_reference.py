"""Installment competence — add reference_month and reference_year.

The competence month is the month in which an installment is listed. Existing
rows are backfilled from the `due_date` month/year (the rule for non-credit
expenses); migration 003 later corrects credit card rows.

Revision ID: 002
Revises: 001
Create Date: 2026-11-10

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX_NAME = "idx_installment_reference"


def upgrade() -> None:
    with op.batch_alter_table("installment") as batch:
        batch.add_column(sa.Column("reference_month", sa.Integer, nullable=True))
        batch.add_column(sa.Column("reference_year", sa.Integer, nullable=True))

    op.execute(
        "UPDATE installment SET "
        "reference_month = CAST(substr(due_date, 6, 2) AS INTEGER), "
        "reference_year = CAST(substr(due_date, 1, 4) AS INTEGER)"
    )

    with op.batch_alter_table("installment") as batch:
        batch.alter_column(
            "reference_month", existing_type=sa.Integer, nullable=False
        )
        batch.alter_column(
            "reference_year", existing_type=sa.Integer, nullable=False
        )

    op.create_index(
        INDEX_NAME, "installment", ["reference_year", "reference_month"]
    )


def downgrade() -> None:
    op.drop_index(INDEX_NAME, table_name="installment")
    with op.batch_alter_table("installment") as batch:
        batch.drop_column("reference_year")
        batch.drop_column("reference_month")
