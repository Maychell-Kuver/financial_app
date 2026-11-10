"""Recalculate credit card due dates and competence in place.

Credit card installments saved before the fix have a wrong `due_date` (the old
rule ignored the purchase date and the card closing day). This migration
recomputes `due_date`, `reference_month` and `reference_year` with
`core.services.due_date.calculate_credit_schedule` for credit expenses that have
a `purchase_date`. Installment ids are never touched, so `payment.installment_id`
stays valid. Only differing values are written, which makes it idempotent.

Pix, boleto, cash, debit and credit without `purchase_date` are never selected
(they keep the competence backfilled by 002).

Revision ID: 003
Revises: 002
Create Date: 2026-11-10

"""

import logging
from typing import Sequence, Union

from alembic import op

from db.migrations._credit_recalc import recalculate_credit_installments

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_logger = logging.getLogger("db.migrations.003")


def upgrade() -> None:
    # Selection, skip/log and idempotent UPDATE live in the shared helper so
    # migration 004 can re-apply the (current) core rule the same way.
    recalculate_credit_installments(op.get_bind(), _logger)


def downgrade() -> None:
    # No-op: the previous (wrong) due dates cannot be reconstructed. The backup
    # taken by db.bootstrap before migrating is the rollback path.
    pass
