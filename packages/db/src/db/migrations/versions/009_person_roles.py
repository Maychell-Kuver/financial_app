"""Person roles — replace the exclusive `type` with can_own / can_be_debtor.

A person can now own expenses and owe them at the same time (e.g. a spouse).
`type` ('member' | 'debtor') is split into two INTEGER 0/1 flags, backfilled as
member -> can_own=1, can_be_debtor=0 and debtor -> can_own=0, can_be_debtor=1.
The `type` column and its ck_person_type CHECK are dropped, and
ck_person_has_role requires at least one role. New rows that omit both flags
become owners (server defaults 1 / 0), like the former default type 'member'.

Downgrade rebuilds `type`: anyone who can own becomes 'member', the rest
'debtor'. A person holding BOTH roles therefore loses the debtor role on
downgrade (accepted, documented loss); db.bootstrap keeps the .db backup.

Revision ID: 009
Revises: 008
Create Date: 2026-12-04

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "009"
down_revision: Union[str, None] = "008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_CHECK = "ck_person_type"
NEW_CHECK = "ck_person_has_role"
_ROLE_COLUMNS = ("can_own", "can_be_debtor")


def _ensure_columns_absent(names: Sequence[str]) -> None:
    """Fail loudly if a column already exists (batch add_column would overwrite)."""
    inspector = sa.inspect(op.get_bind())
    existing = {col["name"] for col in inspector.get_columns("person")}
    clashes = [name for name in names if name in existing]
    if clashes:
        raise RuntimeError(
            f"person already has columns {clashes}; expected none of {list(names)}"
        )


def _add_role_columns() -> None:
    with op.batch_alter_table("person") as batch:
        for name, default in (("can_own", "1"), ("can_be_debtor", "0")):
            batch.add_column(
                sa.Column(
                    name,
                    sa.Integer(),
                    nullable=False,
                    server_default=sa.text(default),
                )
            )


def _backfill_roles_from_type() -> None:
    op.execute(
        "UPDATE person SET "
        "can_own = CASE WHEN type = 'member' THEN 1 ELSE 0 END, "
        "can_be_debtor = CASE WHEN type = 'debtor' THEN 1 ELSE 0 END"
    )


def upgrade() -> None:
    _ensure_columns_absent(_ROLE_COLUMNS)
    _add_role_columns()
    _backfill_roles_from_type()
    with op.batch_alter_table("person") as batch:
        batch.drop_constraint(OLD_CHECK, type_="check")
        batch.drop_column("type")
        batch.create_check_constraint(NEW_CHECK, "can_own = 1 OR can_be_debtor = 1")


def downgrade() -> None:
    _ensure_columns_absent(["type"])
    with op.batch_alter_table("person") as batch:
        batch.add_column(
            sa.Column(
                "type",
                sa.String(),
                nullable=False,
                server_default=sa.text("'member'"),
            )
        )
    op.execute("UPDATE person SET type = CASE WHEN can_own = 1 THEN 'member' ELSE 'debtor' END")
    with op.batch_alter_table("person") as batch:
        batch.drop_constraint(NEW_CHECK, type_="check")
        for name in reversed(_ROLE_COLUMNS):
            batch.drop_column(name)
        batch.create_check_constraint(OLD_CHECK, "type IN ('member','debtor')")
