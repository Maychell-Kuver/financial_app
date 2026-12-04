"""Vale (voucher card) — new tables and 'voucher' payment method type.

Creates `voucher_card` (1:1 subtype of payment_method, with its owner person)
and `voucher_recharge_term` (recharge amount in INTEGER centavos and day, valid
from a year/month; one row per change). Widens the CHECK on
`payment_method.type` to accept 'voucher' (batch mode: SQLite cannot alter a
CHECK in place). The `card` table is untouched.

Atomicity: an existing table makes upgrade fail before any change, so the
revision stays at 005; db.bootstrap keeps the .db backup. The downgrade refuses
to run while a 'voucher' payment method exists, because restoring the old CHECK
would otherwise fail halfway.

Revision ID: 006
Revises: 005
Create Date: 2026-12-03

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "006"
down_revision: Union[str, None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CHECK_NAME = "ck_payment_method_type"
_NEW_TABLES = ("voucher_card", "voucher_recharge_term")
_OLD_TYPES = "type IN ('cash', 'pix', 'boleto', 'card')"
_NEW_TYPES = "type IN ('cash', 'pix', 'boleto', 'card', 'voucher')"


def _ensure_tables_absent() -> None:
    """Fail loudly if a table already exists (create_table would be ambiguous)."""
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    clashes = [name for name in _NEW_TABLES if name in existing]
    if clashes:
        raise RuntimeError(
            f"tables {clashes} already exist; expected none of {list(_NEW_TABLES)}"
        )


def _replace_type_check(expression: str) -> None:
    with op.batch_alter_table("payment_method") as batch:
        batch.drop_constraint(CHECK_NAME, type_="check")
        batch.create_check_constraint(CHECK_NAME, expression)


def _create_voucher_card() -> None:
    op.create_table(
        "voucher_card",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "payment_method_id",
            sa.Integer,
            sa.ForeignKey("payment_method.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "owner_person_id",
            sa.Integer,
            sa.ForeignKey("person.id"),
            nullable=False,
        ),
        sa.Column("nickname", sa.String, nullable=False),
    )


def _create_recharge_term() -> None:
    op.create_table(
        "voucher_recharge_term",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "voucher_card_id",
            sa.Integer,
            sa.ForeignKey("voucher_card.id"),
            nullable=False,
        ),
        sa.Column("valid_from_year", sa.Integer, nullable=False),
        sa.Column("valid_from_month", sa.Integer, nullable=False),
        sa.Column("amount_centavos", sa.Integer, nullable=False),
        sa.Column("recharge_day", sa.Integer, nullable=False),
        sa.UniqueConstraint(
            "voucher_card_id",
            "valid_from_year",
            "valid_from_month",
            name="uq_voucher_term_period",
        ),
        sa.CheckConstraint(
            "valid_from_month BETWEEN 1 AND 12", name="ck_voucher_term_month"
        ),
        sa.CheckConstraint("amount_centavos > 0", name="ck_voucher_term_amount"),
        sa.CheckConstraint(
            "recharge_day BETWEEN 1 AND 31", name="ck_voucher_term_day"
        ),
    )


def _ensure_no_voucher_methods() -> None:
    count = op.get_bind().execute(
        sa.text("SELECT COUNT(*) FROM payment_method WHERE type = 'voucher'")
    ).scalar_one()
    if count:
        raise RuntimeError(
            f"cannot downgrade: {count} payment method(s) of type 'voucher' exist; "
            "delete the voucher cards first"
        )


def upgrade() -> None:
    _ensure_tables_absent()
    _create_voucher_card()
    _create_recharge_term()
    _replace_type_check(_NEW_TYPES)


def downgrade() -> None:
    _ensure_no_voucher_methods()
    op.drop_table("voucher_recharge_term")
    op.drop_table("voucher_card")
    _replace_type_check(_OLD_TYPES)
