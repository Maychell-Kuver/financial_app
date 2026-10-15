"""Initial schema — the seven core tables and their indexes.

Mirrors the DDL in docs/database.md: person, category, payment_method, card,
expense, installment, payment. Monetary values are INTEGER centavos; dates are
ISO strings (TEXT).

Revision ID: 001
Revises:
Create Date: 2026-10-15

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "person",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String, nullable=False, unique=True),
    )

    op.create_table(
        "category",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String, nullable=False, unique=True),
        sa.Column(
            "requires_debtor", sa.Integer, nullable=False, server_default="0"
        ),
    )

    op.create_table(
        "payment_method",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String, nullable=False, unique=True),
        sa.Column("type", sa.String, nullable=False),
        sa.CheckConstraint(
            "type IN ('cash', 'pix', 'boleto', 'card')",
            name="ck_payment_method_type",
        ),
    )

    op.create_table(
        "card",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "payment_method_id",
            sa.Integer,
            sa.ForeignKey("payment_method.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("nickname", sa.String, nullable=False),
        sa.Column("bank", sa.String, nullable=False),
        sa.Column("closing_day", sa.Integer, nullable=False),
        sa.Column("due_day", sa.Integer, nullable=False),
    )

    op.create_table(
        "expense",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("group_id", sa.Integer, nullable=True),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("total_amount", sa.Integer, nullable=False),
        sa.Column("purchase_date", sa.String, nullable=True),
        sa.Column("ref_month", sa.Integer, nullable=False),
        sa.Column("ref_year", sa.Integer, nullable=False),
        sa.Column(
            "person_id", sa.Integer, sa.ForeignKey("person.id"), nullable=False
        ),
        sa.Column(
            "debtor_id", sa.Integer, sa.ForeignKey("person.id"), nullable=True
        ),
        sa.Column(
            "category_id",
            sa.Integer,
            sa.ForeignKey("category.id"),
            nullable=False,
        ),
        sa.Column(
            "payment_method_id",
            sa.Integer,
            sa.ForeignKey("payment_method.id"),
            nullable=False,
        ),
        sa.Column("modality", sa.String, nullable=True),
        sa.Column(
            "total_installments", sa.Integer, nullable=False, server_default="1"
        ),
        sa.CheckConstraint(
            "ref_month BETWEEN 1 AND 12", name="ck_expense_ref_month"
        ),
        sa.CheckConstraint(
            "modality IN ('credit', 'debit')", name="ck_expense_modality"
        ),
    )

    op.create_table(
        "installment",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "expense_id",
            sa.Integer,
            sa.ForeignKey("expense.id"),
            nullable=False,
        ),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("amount", sa.Integer, nullable=False),
        sa.Column("due_date", sa.String, nullable=False),
    )

    op.create_table(
        "payment",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "installment_id",
            sa.Integer,
            sa.ForeignKey("installment.id"),
            nullable=False,
        ),
        sa.Column("date", sa.String, nullable=False),
        sa.Column("amount", sa.Integer, nullable=False),
    )

    op.create_index("idx_expense_period", "expense", ["ref_year", "ref_month"])
    op.create_index("idx_expense_person", "expense", ["person_id"])
    op.create_index("idx_expense_debtor", "expense", ["debtor_id"])
    op.create_index("idx_expense_group", "expense", ["group_id"])
    op.create_index("idx_installment_expense", "installment", ["expense_id"])
    op.create_index("idx_installment_due", "installment", ["due_date"])
    op.create_index("idx_payment_installment", "payment", ["installment_id"])


def downgrade() -> None:
    op.drop_index("idx_payment_installment", table_name="payment")
    op.drop_index("idx_installment_due", table_name="installment")
    op.drop_index("idx_installment_expense", table_name="installment")
    op.drop_index("idx_expense_group", table_name="expense")
    op.drop_index("idx_expense_debtor", table_name="expense")
    op.drop_index("idx_expense_person", table_name="expense")
    op.drop_index("idx_expense_period", table_name="expense")

    op.drop_table("payment")
    op.drop_table("installment")
    op.drop_table("expense")
    op.drop_table("card")
    op.drop_table("payment_method")
    op.drop_table("category")
    op.drop_table("person")
