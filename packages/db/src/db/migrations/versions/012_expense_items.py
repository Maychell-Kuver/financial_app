"""Expense items — item catalog (groups, subgroups, products) and expense_item.

Purely additive: four new tables, no existing row is touched. The migration also
seeds example groups and subgroups (Dieta, Besteira, Limpeza); the user can
deactivate what they do not use. Downgrade drops the four tables (items and the
catalog are lost, expenses are kept).

Revision ID: 012
Revises: 011
Create Date: 2026-12-14

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "012"
down_revision: Union[str, None] = "011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_TABLES = ("item_group", "item_subgroup", "product", "expense_item")

# Example classification the user's first notes need; ids are explicit so the
# subgroup rows can reference their group inside this same migration.
SEED_GROUPS: tuple[tuple[int, str, tuple[str, ...]], ...] = (
    (1, "Dieta", ("Carne", "Carboidrato", "Verdura", "Fruta")),
    (2, "Besteira", ("Chocolate", "Salgadinho", "Refrigerante")),
    (3, "Limpeza", ("Geral",)),
)


def _ensure_tables_absent() -> None:
    """Fail loudly if a table already exists (a silent create would hide drift)."""
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    clash = [name for name in NEW_TABLES if name in existing]
    if clash:
        raise RuntimeError(f"tables already exist: {clash!r}; expected none")


def _create_catalog_tables() -> None:
    op.create_table(
        "item_group",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(), nullable=False, unique=True),
        sa.Column("active", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_table(
        "item_subgroup",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("item_group.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("active", sa.Integer(), nullable=False, server_default="1"),
        sa.UniqueConstraint("group_id", "name", name="uq_item_subgroup_group_name"),
    )
    op.create_table(
        "product",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(), nullable=False, unique=True),
        sa.Column("unit_family", sa.String(), nullable=False),
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("item_group.id"), nullable=False),
        sa.Column(
            "subgroup_id", sa.Integer(), sa.ForeignKey("item_subgroup.id"), nullable=False
        ),
        sa.Column("active", sa.Integer(), nullable=False, server_default="1"),
        sa.CheckConstraint(
            "unit_family IN ('mass', 'volume', 'count')", name="ck_product_unit_family"
        ),
    )


def _create_expense_item_table() -> None:
    op.create_table(
        "expense_item",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("expense_id", sa.Integer(), sa.ForeignKey("expense.id"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("product.id"), nullable=False),
        sa.Column("quantity_base", sa.Integer(), nullable=False),
        sa.Column("unit_input", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("item_group.id"), nullable=False),
        sa.Column(
            "subgroup_id", sa.Integer(), sa.ForeignKey("item_subgroup.id"), nullable=False
        ),
        sa.CheckConstraint("quantity_base >= 0", name="ck_expense_item_quantity"),
        sa.CheckConstraint("amount >= 0", name="ck_expense_item_amount"),
    )
    op.create_index("idx_expense_item_expense", "expense_item", ["expense_id"])
    op.create_index("idx_expense_item_product", "expense_item", ["product_id"])


def _seed_groups() -> None:
    groups = sa.table("item_group", sa.column("id"), sa.column("name"))
    subgroups = sa.table("item_subgroup", sa.column("group_id"), sa.column("name"))
    op.bulk_insert(groups, [{"id": gid, "name": name} for gid, name, _ in SEED_GROUPS])
    op.bulk_insert(
        subgroups,
        [
            {"group_id": gid, "name": sub}
            for gid, _, subs in SEED_GROUPS
            for sub in subs
        ],
    )


def upgrade() -> None:
    _ensure_tables_absent()
    _create_catalog_tables()
    _create_expense_item_table()
    _seed_groups()


def downgrade() -> None:
    op.drop_index("idx_expense_item_product", table_name="expense_item")
    op.drop_index("idx_expense_item_expense", table_name="expense_item")
    for name in reversed(NEW_TABLES):
        op.drop_table(name)
