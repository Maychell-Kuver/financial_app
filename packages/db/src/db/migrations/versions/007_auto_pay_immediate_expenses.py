"""Register as paid the expenses that settle immediately.

Cash, Vale, debit card and pix expenses saved before the expense form started
creating payments have installments with no payment, so they show as pending.
This migration creates the missing payments with the same rule the form uses
(``core.services.auto_payment``): pix in installments pays only the installment
of the expense reference month. Installments that already have a payment are
left alone, so it is idempotent.

Revision ID: 007
Revises: 006
Create Date: 2026-12-03

"""

import logging
from typing import Sequence, Union

from alembic import op

from db.migrations._auto_payment_backfill import backfill_auto_payments

revision: str = "007"
down_revision: Union[str, None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_logger = logging.getLogger("db.migrations.007")


def upgrade() -> None:
    backfill_auto_payments(op.get_bind(), _logger)


def downgrade() -> None:
    # No-op: auto-created payments cannot be told apart from manual ones. The
    # backup taken by db.bootstrap before migrating is the rollback path.
    pass
