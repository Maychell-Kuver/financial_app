"""Debt to a person — creditor role, payment info, expense.creditor_id, 'person_debt'.

A person may now be a creditor (someone the user owes): `person.can_be_creditor`
(INTEGER 0/1, default 0) and `person.payment_info` (free text, default '') where
the user notes how to pay ("Pix para CPF: ...", "Depositar na conta X").
`ck_person_has_role` accepts the creditor role as a valid role. `expense.creditor_id`
(FK person, nullable) links a debt to its creditor, and `payment_method.type`
accepts 'person_debt'. The 'Dívida com pessoa' payment method itself is NOT
inserted here: the desktop bootstrap ensures it on every start (idempotent),
which also covers databases that already exist.

Downgrade is refused while data would be lost: a person who is ONLY a creditor
(the old CHECK would reject the row) or an expense that uses a 'person_debt'
method. An unused 'Dívida com pessoa' method is removed. A person holding the
creditor role next to another role keeps the other role and loses the creditor
flag and payment_info (accepted, documented loss); db.bootstrap keeps the .db
backup.

Revision ID: 013
Revises: 012
Create Date: 2026-12-15

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "013"
down_revision: Union[str, None] = "012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROLE_CHECK = "ck_person_has_role"
_OLD_ROLES = "can_own = 1 OR can_be_debtor = 1"
_NEW_ROLES = "can_own = 1 OR can_be_debtor = 1 OR can_be_creditor = 1"
TYPE_CHECK = "ck_payment_method_type"
_OLD_TYPES = "type IN ('cash', 'pix', 'boleto', 'card', 'voucher')"
_NEW_TYPES = "type IN ('cash', 'pix', 'boleto', 'card', 'voucher', 'person_debt')"
CREDITOR_FK = "fk_expense_creditor_id_person"
_PERSON_COLUMNS = ("can_be_creditor", "payment_info")


def _ensure_columns_absent(table: str, names: Sequence[str]) -> None:
    """Fail loudly if a column already exists (batch add_column would overwrite)."""
    inspector = sa.inspect(op.get_bind())
    existing = {col["name"] for col in inspector.get_columns(table)}
    clashes = [name for name in names if name in existing]
    if clashes:
        raise RuntimeError(
            f"{table} already has columns {clashes}; expected none of {list(names)}"
        )


def _scalar(sql: str) -> int:
    return int(op.get_bind().execute(sa.text(sql)).scalar_one())


def _replace_check(table: str, name: str, expression: str) -> None:
    with op.batch_alter_table(table) as batch:
        batch.drop_constraint(name, type_="check")
        batch.create_check_constraint(name, expression)


def _add_person_columns() -> None:
    with op.batch_alter_table("person") as batch:
        batch.add_column(
            sa.Column(
                "can_be_creditor", sa.Integer(), nullable=False,
                server_default=sa.text("0"),
            )
        )
        batch.add_column(
            sa.Column(
                "payment_info", sa.String(), nullable=False,
                server_default=sa.text("''"),
            )
        )


def _add_expense_creditor() -> None:
    with op.batch_alter_table("expense") as batch:
        batch.add_column(sa.Column("creditor_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(CREDITOR_FK, "person", ["creditor_id"], ["id"])


def _ensure_downgrade_is_lossless() -> None:
    only_creditors = _scalar(
        "SELECT COUNT(*) FROM person"
        " WHERE can_be_creditor = 1 AND can_own = 0 AND can_be_debtor = 0"
    )
    if only_creditors:
        raise RuntimeError(
            f"cannot downgrade: {only_creditors} person(s) are only creditor; "
            "give them another role or remove them first"
        )
    used = _scalar(
        "SELECT COUNT(*) FROM expense e JOIN payment_method m"
        " ON m.id = e.payment_method_id WHERE m.type = 'person_debt'"
    )
    if used:
        raise RuntimeError(
            f"cannot downgrade: {used} expense(s) use a 'person_debt' payment "
            "method; delete those expenses first"
        )


def upgrade() -> None:
    _ensure_columns_absent("person", _PERSON_COLUMNS)
    _ensure_columns_absent("expense", ("creditor_id",))
    _add_person_columns()
    _replace_check("person", ROLE_CHECK, _NEW_ROLES)
    _add_expense_creditor()
    _replace_check("payment_method", TYPE_CHECK, _NEW_TYPES)


def downgrade() -> None:
    _ensure_downgrade_is_lossless()
    op.execute("DELETE FROM payment_method WHERE type = 'person_debt'")
    _replace_check("payment_method", TYPE_CHECK, _OLD_TYPES)
    with op.batch_alter_table("expense") as batch:
        batch.drop_constraint(CREDITOR_FK, type_="foreignkey")
        batch.drop_column("creditor_id")
    with op.batch_alter_table("person") as batch:
        batch.drop_constraint(ROLE_CHECK, type_="check")
        for name in reversed(_PERSON_COLUMNS):
            batch.drop_column(name)
        batch.create_check_constraint(ROLE_CHECK, _OLD_ROLES)
