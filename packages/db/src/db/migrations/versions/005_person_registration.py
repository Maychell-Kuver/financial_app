"""Person registration — add type, salary, tithe/offering flags and active.

Adds seven NOT NULL columns to `person` with server defaults, so existing rows
become active members with zeroed money fields (id and name untouched). Money is
INTEGER centavos; tithe, offering and net salary are never stored. A CHECK
constraint restricts `type` to 'member' or 'debtor'.

Atomicity (Req 1.8): any failure propagates, the DDL transaction is rolled back
and the revision stays at 004; db.bootstrap keeps the .db backup.

Revision ID: 005
Revises: 004
Create Date: 2026-11-20

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CHECK_NAME = "ck_person_type"
# (name, type, raw server default) — raw SQL text so PRAGMA shows 'member' / 0 / 1.
_COLUMNS: list[tuple[str, sa.types.TypeEngine, str]] = [
    ("type", sa.String(), "'member'"),
    ("gross_salary", sa.Integer(), "0"),
    ("salary_deductions", sa.Integer(), "0"),
    ("is_tither", sa.Integer(), "0"),
    ("is_offerer", sa.Integer(), "0"),
    ("offering_percent", sa.Integer(), "0"),
    ("active", sa.Integer(), "1"),
]


def _ensure_columns_absent() -> None:
    """Fail loudly if a column already exists (batch add_column would overwrite)."""
    inspector = sa.inspect(op.get_bind())
    existing = {col["name"] for col in inspector.get_columns("person")}
    clashes = [name for name, _, _ in _COLUMNS if name in existing]
    if clashes:
        raise RuntimeError(
            f"person already has columns {clashes}; expected none of "
            f"{[name for name, _, _ in _COLUMNS]}"
        )


def upgrade() -> None:
    _ensure_columns_absent()
    with op.batch_alter_table("person") as batch:
        for name, col_type, default in _COLUMNS:
            batch.add_column(
                sa.Column(
                    name, col_type, nullable=False, server_default=sa.text(default)
                )
            )
        batch.create_check_constraint(CHECK_NAME, "type IN ('member','debtor')")


def downgrade() -> None:
    with op.batch_alter_table("person") as batch:
        batch.drop_constraint(CHECK_NAME, type_="check")
        for name, _, _ in reversed(_COLUMNS):
            batch.drop_column(name)
