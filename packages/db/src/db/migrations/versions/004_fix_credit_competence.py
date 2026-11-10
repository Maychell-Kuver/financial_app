"""Re-apply the invoice competence rule to stored credit installments.

Migration 003 persisted competence with the first-round rule (purchases on or
before the closing day were assigned to the purchase month). The corrected rule
puts them in the previous month. This migration re-runs the shared
recalculation, which uses the current `calculate_credit_schedule`. Installment
ids are never touched, so `payment.installment_id` stays valid. Idempotent: only
differing values are written. On a fresh 001 -> 004 upgrade it is a no-op.

Revision ID: 004
Revises: 003
Create Date: 2026-11-10

"""

import logging
from typing import Sequence, Union

from alembic import op

from db.migrations._credit_recalc import recalculate_credit_installments

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_logger = logging.getLogger("db.migrations.004")


def upgrade() -> None:
    recalculate_credit_installments(op.get_bind(), _logger)


def downgrade() -> None:
    # No-op: the previous competence values cannot be reconstructed. The backup
    # taken by db.bootstrap before migrating is the rollback path.
    pass
