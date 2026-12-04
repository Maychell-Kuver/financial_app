"""Add consider_in_tithe / consider_in_offering to voucher_card.

Records, per Vale, whether the owner (a tither and/or offerer) wants the Vale
counted in the tithe and offering calculation. Existing Vales get False/False,
so nothing changes for anyone until they edit a Vale.

Revision ID: 008
Revises: 007
Create Date: 2026-12-04

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "008"
down_revision: Union[str, None] = "007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = ("consider_in_tithe", "consider_in_offering")


def upgrade() -> None:
    for name in _COLUMNS:
        op.add_column(
            "voucher_card",
            sa.Column(name, sa.Boolean, nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    with op.batch_alter_table("voucher_card") as batch:
        for name in _COLUMNS:
            batch.drop_column(name)
