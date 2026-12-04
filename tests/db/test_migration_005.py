"""Migration 005 tests - extend `person` (type, salary, tithe/offering flags, active).

TDD red phase: revision "005" does not exist yet, so every test that needs it
fails (asserted explicitly by `_require_revision_005`, so tests that expect an
error cannot pass for the wrong reason - "revision not found").

The database is built at revision 004, seeded with raw SQL, then upgraded.
Expected values are fixed literals taken from requirements 1.1-1.8.
"""

import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from hypothesis import HealthCheck, given
from hypothesis import strategies as st

from tests.pbt import pbt_settings

from db.bootstrap import build_alembic_config
from db.session import create_db_engine

NEW_COLUMNS = [
    "type",
    "gross_salary",
    "salary_deductions",
    "is_tither",
    "is_offerer",
    "offering_percent",
    "active",
]
PERSON_COLUMNS_004 = ["id", "name"]
PERSON_COLUMNS_005 = PERSON_COLUMNS_004 + NEW_COLUMNS
DEFAULT_ROW = ("member", 0, 0, 0, 0, 0, 1)
_SELECT_NEW = ", ".join(NEW_COLUMNS)

# Dedicated 2-char-safe alphabet keeps generated names UNIQUE-friendly and valid.
_name = st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=12)


@dataclass
class Db:
    """Raw-SQL helper over a database file and its Alembic config."""

    path: Path
    config: Config

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def seed_catalog(self) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO category (id, name, requires_debtor) VALUES (1, 'Geral', 0)"
            )
            conn.execute(
                "INSERT INTO payment_method (id, name, type) VALUES (1, 'Pix', 'pix')"
            )

    def add_person(self, person_id: int, name: str) -> None:
        with self.connect() as conn:
            conn.execute("INSERT INTO person (id, name) VALUES (?, ?)", (person_id, name))

    def add_expense(self, expense_id: int, owner: int, debtor: int | None) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO expense (id, name, total_amount, ref_month, ref_year, "
                "person_id, debtor_id, category_id, payment_method_id, "
                "total_installments) VALUES (?, 'e', 1000, 1, 2026, ?, ?, 1, 1, 1)",
                (expense_id, owner, debtor),
            )

    def people(self) -> list[tuple[int, str]]:
        with self.connect() as conn:
            return conn.execute("SELECT id, name FROM person ORDER BY id").fetchall()

    def expenses(self) -> list[tuple[int, int, int | None]]:
        with self.connect() as conn:
            return conn.execute(
                "SELECT id, person_id, debtor_id FROM expense ORDER BY id"
            ).fetchall()

    def new_columns(self) -> list[tuple[int, str, int, int, int, int, int]]:
        with self.connect() as conn:
            return conn.execute(
                f"SELECT id, {_SELECT_NEW} FROM person ORDER BY id"
            ).fetchall()

    def person_columns(self) -> list[str]:
        with self.connect() as conn:
            return [r[1] for r in conn.execute("PRAGMA table_info(person)")]

    def table_info(self) -> dict[str, tuple[str, int, str | None]]:
        with self.connect() as conn:
            return {
                r[1]: (r[2], r[3], r[4]) for r in conn.execute("PRAGMA table_info(person)")
            }

    def version(self) -> str | None:
        with self.connect() as conn:
            row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
        return row[0] if row else None

    def upgrade(self) -> None:
        _require_revision_005(self.config)
        command.upgrade(self.config, "005")

    def downgrade(self) -> None:
        _require_revision_005(self.config)
        command.downgrade(self.config, "004")


def _require_revision_005(config: Config) -> None:
    """Fail for the right reason when the migration file is still missing."""
    script = ScriptDirectory.from_config(config)
    revision = script.get_revision("005")
    assert revision is not None, "migration revision '005' does not exist yet"
    assert revision.down_revision == "004", (
        f"revision 005 down_revision is {revision.down_revision!r}; expected '004'"
    )


def _build_db(directory: Path, name: str = "mig005.db") -> Db:
    path = directory / name
    config = build_alembic_config(f"sqlite:///{path}")
    command.upgrade(config, "004")
    db = Db(path=path, config=config)
    db.seed_catalog()
    return db


@pytest.fixture
def db004(tmp_path: Path) -> Db:
    """Database at revision 004 with a category and a payment method."""
    return _build_db(tmp_path)


@pytest.fixture(scope="module")
def template_004(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Revision-004 database file, copied per Hypothesis example (speed)."""
    return _build_db(tmp_path_factory.mktemp("tpl005"), "template.db").path


# --- schema and defaults (Req 1.1, 1.2, 1.3) --------------------------------


def test_upgrade_adds_the_seven_columns(db004: Db) -> None:
    db004.upgrade()
    assert db004.person_columns() == PERSON_COLUMNS_005


def test_new_columns_are_not_null_with_server_defaults(db004: Db) -> None:
    db004.upgrade()
    info = db004.table_info()
    defaults = {col: info[col][2] for col in NEW_COLUMNS}
    assert defaults == {
        "type": "'member'",
        "gross_salary": "0",
        "salary_deductions": "0",
        "is_tither": "0",
        "is_offerer": "0",
        "offering_percent": "0",
        "active": "1",
    }
    assert all(info[col][1] == 1 for col in NEW_COLUMNS)  # NOT NULL


def test_insert_with_name_only_uses_the_server_defaults(db004: Db) -> None:
    db004.upgrade()
    db004.add_person(1, "Ana")
    assert db004.new_columns() == [(1, *DEFAULT_ROW)]


def test_no_derived_value_columns_exist(db004: Db) -> None:
    db004.upgrade()
    # Exact names: substring matching wrongly rejected the required `is_tither`.
    forbidden = {
        "tithe", "tithe_amount", "tithe_value", "dizimo", "dizimo_valor",
        "offering", "offering_amount", "offering_value", "oferta", "oferta_valor",
        "net", "net_salary", "salary_net", "liquido", "salario_liquido",
    }
    assert not [c for c in db004.person_columns() if c in forbidden]


def test_check_rejects_unknown_type_on_insert(db004: Db) -> None:
    db004.upgrade()
    with pytest.raises(sqlite3.IntegrityError):
        with db004.connect() as conn:
            conn.execute("INSERT INTO person (name, type) VALUES ('Zed', 'alien')")


def test_check_rejects_unknown_type_on_update_and_keeps_data(db004: Db) -> None:
    db004.add_person(1, "Ana")
    db004.upgrade()
    before = db004.new_columns()
    with pytest.raises(sqlite3.IntegrityError):
        with db004.connect() as conn:
            conn.execute("UPDATE person SET type = 'alien' WHERE id = 1")
    assert db004.new_columns() == before


@pytest.mark.parametrize("valid", ["member", "debtor"])
def test_check_accepts_member_and_debtor(db004: Db, valid: str) -> None:
    db004.upgrade()
    with db004.connect() as conn:
        conn.execute("INSERT INTO person (name, type) VALUES ('Ok', ?)", (valid,))
    assert db004.new_columns()[0][1] == valid


def test_name_stays_unique_after_upgrade(db004: Db) -> None:
    db004.upgrade()
    db004.add_person(1, "Ana")
    with pytest.raises(sqlite3.IntegrityError):
        db004.add_person(2, "Ana")


def test_expense_foreign_keys_to_person_survive(db004: Db) -> None:
    db004.upgrade()
    with db004.connect() as conn:
        fks = conn.execute("PRAGMA foreign_key_list(expense)").fetchall()
    to_person = sorted(fk[3] for fk in fks if fk[2] == "person")
    assert to_person == ["debtor_id", "person_id"]


# --- data preservation (Req 1.5, 1.6) ---------------------------------------


def test_existing_people_become_active_members_with_zeros(db004: Db) -> None:
    db004.add_person(1, "Sueli")
    db004.add_person(7, "Pai")
    db004.upgrade()
    assert db004.people() == [(1, "Sueli"), (7, "Pai")]
    assert db004.new_columns() == [(1, *DEFAULT_ROW), (7, *DEFAULT_ROW)]


def test_existing_expenses_keep_their_person_links(db004: Db) -> None:
    db004.add_person(1, "Sueli")
    db004.add_person(2, "Pai")
    db004.add_expense(10, owner=1, debtor=2)
    db004.add_expense(11, owner=2, debtor=None)
    db004.upgrade()
    assert db004.expenses() == [(10, 1, 2), (11, 2, None)]
    assert len(db004.people()) == 2


# --- downgrade (Req 1.7) ----------------------------------------------------


def test_downgrade_restores_004_schema_and_keeps_data(db004: Db) -> None:
    db004.add_person(1, "Sueli")
    db004.add_person(2, "Pai")
    db004.add_expense(10, owner=1, debtor=2)
    db004.upgrade()
    db004.downgrade()
    assert db004.person_columns() == PERSON_COLUMNS_004
    assert db004.people() == [(1, "Sueli"), (2, "Pai")]
    assert db004.expenses() == [(10, 1, 2)]
    assert db004.version() == "004"


# --- atomic failure (Req 1.8) -----------------------------------------------


def test_failed_upgrade_leaves_schema_at_004(db004: Db) -> None:
    """A pre-existing `active` column makes the 005 ADD COLUMN collide."""
    _require_revision_005(db004.config)
    db004.add_person(1, "Sueli")
    with db004.connect() as conn:
        conn.execute("ALTER TABLE person ADD COLUMN active INTEGER")
    columns_before = db004.person_columns()

    with pytest.raises(Exception):
        command.upgrade(db004.config, "005")

    assert db004.version() == "004"
    assert db004.person_columns() == columns_before
    assert db004.people() == [(1, "Sueli")]


# --- Property 9 -------------------------------------------------------------

_bad_type = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
    max_size=20,
).filter(lambda value: value not in ("member", "debtor"))


@pytest.fixture
def engine_at_005(tmp_path: Path):
    """Engine on a database pinned at revision 005 (head no longer has `type`).

    Migration 009 replaces `person.type` with role flags, so the type CHECK of
    Property 9 only exists at 005; the property itself is unchanged.
    """
    path = tmp_path / "at005.db"
    command.upgrade(build_alembic_config(f"sqlite:///{path}"), "005")
    engine = create_db_engine(f"sqlite:///{path}")
    yield engine
    engine.dispose()


# Feature: person-registration, Property 9: CHECK do tipo rejeita valores inválidos
# Validates: Requirements 1.4
@pbt_settings(100, deadline=None, suppress_health_check=list(HealthCheck))
@given(bad_type=_bad_type, use_update=st.booleans())
def test_property_9_check_rejects_invalid_type_and_keeps_data(
    engine_at_005, bad_type: str, use_update: bool
) -> None:
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    # The engine fixture is reused across examples, so the whole example runs in
    # one transaction that is rolled back at the end. SQLite undoes only the
    # failing statement, so `after` is read in the same transaction as `before`.
    select_all = text(f"SELECT id, name, {_SELECT_NEW} FROM person ORDER BY id")
    statement = (
        text("UPDATE person SET type = :t WHERE id = 1")
        if use_update
        else text("INSERT INTO person (name, type) VALUES ('Novo', :t)")
    )
    with engine_at_005.connect() as conn:
        try:
            conn.execute(text("INSERT INTO person (id, name) VALUES (1, 'Base')"))
            before = conn.execute(select_all).all()
            with pytest.raises(IntegrityError):
                conn.execute(statement, {"t": bad_type})
            after = conn.execute(select_all).all()
        finally:
            conn.rollback()
    assert after == before


# --- Property 10 ------------------------------------------------------------


@st.composite
def people_and_expenses(
    draw: st.DrawFn,
) -> tuple[list[tuple[int, str]], list[tuple[int, int, int | None]]]:
    """Unique-named people (ids 1..n) and expenses linked to them."""
    names = draw(st.lists(_name, min_size=1, max_size=6, unique=True))
    people = [(index, name) for index, name in enumerate(names, start=1)]
    ids = st.sampled_from([pid for pid, _ in people])
    links = draw(st.lists(st.tuples(ids, st.one_of(st.none(), ids)), max_size=6))
    expenses = [(i, owner, debtor) for i, (owner, debtor) in enumerate(links, start=1)]
    return people, expenses


# Feature: person-registration, Property 10: Migration 005 preserva dados
# Validates: Requirements 1.5, 1.6, 1.7
@pbt_settings(100, deadline=None, suppress_health_check=list(HealthCheck))
@given(data=people_and_expenses())
def test_property_10_migration_preserves_people_and_expenses(
    template_004: Path,
    tmp_path_factory: pytest.TempPathFactory,
    data: tuple[list[tuple[int, str]], list[tuple[int, int, int | None]]],
) -> None:
    people, expenses = data
    path = tmp_path_factory.mktemp("ex005") / "ex.db"
    shutil.copy(template_004, path)
    db = Db(path=path, config=build_alembic_config(f"sqlite:///{path}"))
    for person_id, name in people:
        db.add_person(person_id, name)
    for expense_id, owner, debtor in expenses:
        db.add_expense(expense_id, owner, debtor)

    db.upgrade()
    assert db.people() == people
    assert db.expenses() == expenses
    assert db.new_columns() == [(pid, *DEFAULT_ROW) for pid, _ in people]

    db.downgrade()
    assert db.people() == people
    assert db.expenses() == expenses
