from ui.viewmodels.card_management import CardManagementViewModel, CardLoadError
from ui.dto import CardFormValues, CardRow, CardOperationResult

"""Example tests for CardManagementViewModel against a real migrated SQLite.

RED phase of card-management task 4.4: the module under test does not exist
yet, so collection fails with ImportError. Covers create/update/delete, field
validation, case-insensitive duplicates, rollback (via SQLite triggers),
blocked delete and list_cards (Req 1.3, 1.5, 2.7, 2.9, 3.x, 4.x, 5.x, 10.x).
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from db.session import create_db_engine, create_session_factory

from tests.ui.card_support import (
    DbSnapshot,
    reset_card_tables,
    seed_card,
    seed_expense_for,
    take_snapshot,
)
from ui.unit_of_work import unit_of_work

SessionFactory = sessionmaker[Session]


def _form(
    nickname: str = "Nubank",
    bank: str = "Nu Pagamentos",
    closing_day: str = "3",
    due_day: str = "10",
) -> CardFormValues:
    return CardFormValues(nickname, bank, closing_day, due_day)


def _run_sql(session_factory: SessionFactory, statement: str) -> None:
    """Execute raw SQL (test setup only: install/drop failure triggers)."""
    with unit_of_work(session_factory) as session:
        session.execute(text(statement))


@pytest.fixture
def vm(session_factory: SessionFactory) -> CardManagementViewModel:
    reset_card_tables(session_factory)
    return CardManagementViewModel(session_factory)


def _install_trigger(
    session_factory: SessionFactory, event: str, table: str
) -> Iterator[None]:
    _run_sql(
        session_factory,
        f"CREATE TRIGGER fail_card_test BEFORE {event} ON {table} "
        "BEGIN SELECT RAISE(ABORT, 'induced failure'); END",
    )
    try:
        yield
    finally:
        _run_sql(session_factory, "DROP TRIGGER IF EXISTS fail_card_test")


@pytest.fixture
def fail_on_card_insert(session_factory: SessionFactory) -> Iterator[None]:
    yield from _install_trigger(session_factory, "INSERT", "card")


@pytest.fixture
def fail_on_card_update(session_factory: SessionFactory) -> Iterator[None]:
    yield from _install_trigger(session_factory, "UPDATE", "card")


@pytest.fixture
def fail_on_method_delete(session_factory: SessionFactory) -> Iterator[None]:
    yield from _install_trigger(session_factory, "DELETE", "payment_method")


# ---------------------------------------------------------------- create


def test_create_persists_method_and_card(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    result = vm.create(_form())

    assert isinstance(result, CardOperationResult)
    assert result.ok is True and result.card_id is not None
    snap = take_snapshot(session_factory)
    assert [(n, t) for _, n, t in snap.payment_methods] == [("Nubank", "card")]
    card = snap.cards[0]
    assert card.id == result.card_id
    assert card.payment_method_id == snap.payment_methods[0][0]


def test_create_trims_and_persists_all_four_values(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    result = vm.create(_form("  Roxo  ", "  Nu  ", " 7 ", " 31 "))

    assert result.ok is True
    card = take_snapshot(session_factory).cards[0]
    assert (card.nickname, card.bank, card.closing_day, card.due_day) == (
        "Roxo",
        "Nu",
        7,
        31,
    )
    names = [n for _, n, _ in take_snapshot(session_factory).payment_methods]
    assert names == ["Roxo"]


# ---------------------------------------------------------------- update


def test_update_changes_card_and_method_name(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    card = seed_card(session_factory, "Antigo")

    result = vm.update(card.id, _form("Novo", "Outro", "5", "20"))

    assert result.ok is True and result.card_id == card.id
    snap = take_snapshot(session_factory)
    assert [n for _, n, _ in snap.payment_methods] == ["Novo"]
    updated = snap.cards[0]
    assert (updated.nickname, updated.bank) == ("Novo", "Outro")
    assert (updated.closing_day, updated.due_day) == (5, 20)
    assert updated.payment_method_id == card.payment_method_id


def test_update_same_nickname_is_not_duplicate(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    card = seed_card(session_factory, "Nubank")

    result = vm.update(card.id, _form("Nubank", "Novo Banco", "1", "2"))

    assert result.ok is True
    snap = take_snapshot(session_factory)
    assert [n for _, n, _ in snap.payment_methods] == ["Nubank"]
    assert snap.cards[0].bank == "Novo Banco"


def test_update_case_only_change_renames_method(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    card = seed_card(session_factory, "nubank")

    result = vm.update(card.id, _form("Nubank"))

    assert result.ok is True
    snap = take_snapshot(session_factory)
    assert [n for _, n, _ in snap.payment_methods] == ["Nubank"]
    assert snap.cards[0].nickname == "Nubank"


def test_update_keeps_linked_expenses(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    card = seed_card(session_factory, "Antigo")
    seed_expense_for(session_factory, card.payment_method_id)

    result = vm.update(card.id, _form("Renomeado"))

    assert result.ok is True
    assert take_snapshot(session_factory).expense_count == 1


def test_update_unknown_id_reports_the_id(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    before = take_snapshot(session_factory)

    result = vm.update(9999, _form())

    assert result.ok is False
    assert result.message is not None and "9999" in result.message
    assert take_snapshot(session_factory) == before


# ---------------------------------------------------------------- delete


def test_delete_removes_card_and_method(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    card = seed_card(session_factory, "Descartavel")

    result = vm.delete(card.id)

    assert result.ok is True and result.card_id is None
    snap = take_snapshot(session_factory)
    assert snap.payment_methods == [] and snap.cards == []


def test_delete_unknown_id_reports_the_id(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    seed_card(session_factory, "Fica")
    before = take_snapshot(session_factory)

    result = vm.delete(4242)

    assert result.ok is False
    assert result.message is not None and "4242" in result.message
    assert take_snapshot(session_factory) == before


# ------------------------------------------------------------ validation


INVALID_FORMS = [
    pytest.param(_form(nickname=""), id="nickname-empty"),
    pytest.param(_form(nickname="   "), id="nickname-spaces"),
    pytest.param(_form(nickname="x" * 51), id="nickname-51"),
    pytest.param(_form(bank=""), id="bank-empty"),
    pytest.param(_form(bank="   "), id="bank-spaces"),
    pytest.param(_form(bank="x" * 51), id="bank-51"),
    pytest.param(_form(closing_day="0"), id="closing-0"),
    pytest.param(_form(closing_day="32"), id="closing-32"),
    pytest.param(_form(closing_day=""), id="closing-empty"),
    pytest.param(_form(due_day="0"), id="due-0"),
    pytest.param(_form(due_day="32"), id="due-32"),
    pytest.param(_form(due_day="   "), id="due-spaces"),
]


@pytest.mark.parametrize("form", INVALID_FORMS)
def test_create_invalid_form_leaves_database_untouched(
    vm: CardManagementViewModel, session_factory: SessionFactory, form: CardFormValues
) -> None:
    before = take_snapshot(session_factory)

    result = vm.create(form)

    assert result.ok is False
    assert result.field_errors and result.messages
    assert take_snapshot(session_factory) == before


@pytest.mark.parametrize("form", INVALID_FORMS)
def test_update_invalid_form_leaves_database_untouched(
    vm: CardManagementViewModel, session_factory: SessionFactory, form: CardFormValues
) -> None:
    card = seed_card(session_factory, "Original")
    before = take_snapshot(session_factory)

    result = vm.update(card.id, form)

    assert result.ok is False and result.field_errors
    assert take_snapshot(session_factory) == before


@pytest.mark.parametrize("day", ["1", "31"])
def test_boundary_days_are_accepted(vm: CardManagementViewModel, day: str) -> None:
    assert vm.create(_form(closing_day=day, due_day=day)).ok is True


# ------------------------------------------------------------ duplicates


@pytest.mark.parametrize("typed", ["nubank", "NUBANK", "  Nubank  "])
def test_create_duplicate_nickname_is_rejected(
    vm: CardManagementViewModel, session_factory: SessionFactory, typed: str
) -> None:
    seed_card(session_factory, "Nubank")
    before = take_snapshot(session_factory)

    result = vm.create(_form(nickname=typed))

    assert result.ok is False
    expected = f"Já existe uma forma de pagamento com o apelido '{typed}'."
    assert expected in result.messages
    assert take_snapshot(session_factory) == before


def test_update_to_other_cards_nickname_is_rejected(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    seed_card(session_factory, "Nubank")
    other = seed_card(session_factory, "Inter")
    before = take_snapshot(session_factory)

    result = vm.update(other.id, _form(nickname="NUBANK"))

    assert result.ok is False
    expected = "Já existe uma forma de pagamento com o apelido 'NUBANK'."
    assert expected in result.messages
    assert take_snapshot(session_factory) == before


# -------------------------------------------------------------- rollback


def test_create_rollback_leaves_no_orphan_method(
    vm: CardManagementViewModel,
    session_factory: SessionFactory,
    fail_on_card_insert: None,
) -> None:
    before = take_snapshot(session_factory)

    result = vm.create(_form())

    assert result.ok is False and result.messages
    after = take_snapshot(session_factory)
    assert len(after.payment_methods) == len(before.payment_methods) == 0
    assert after == before


def test_update_rollback_keeps_previous_values(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    card = seed_card(session_factory, "Antigo")
    before = take_snapshot(session_factory)
    _run_sql(
        session_factory,
        "CREATE TRIGGER fail_card_test BEFORE UPDATE ON card "
        "BEGIN SELECT RAISE(ABORT, 'induced failure'); END",
    )
    try:
        result = vm.update(card.id, _form("Novo", "Outro", "9", "9"))
    finally:
        _run_sql(session_factory, "DROP TRIGGER IF EXISTS fail_card_test")

    assert result.ok is False and result.messages
    assert take_snapshot(session_factory) == before


def test_delete_rollback_keeps_card_and_method(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    card = seed_card(session_factory, "Fica")
    before = take_snapshot(session_factory)
    _run_sql(
        session_factory,
        "CREATE TRIGGER fail_card_test BEFORE DELETE ON payment_method "
        "BEGIN SELECT RAISE(ABORT, 'induced failure'); END",
    )
    try:
        result = vm.delete(card.id)
    finally:
        _run_sql(session_factory, "DROP TRIGGER IF EXISTS fail_card_test")

    assert result.ok is False and result.messages
    assert take_snapshot(session_factory) == before


# --------------------------------------------------------- blocked delete


@pytest.mark.parametrize(
    ("count", "phrase"), [(1, "1 gasto vinculado"), (3, "3 gastos vinculados")]
)
def test_delete_blocked_by_linked_expenses(
    vm: CardManagementViewModel,
    session_factory: SessionFactory,
    count: int,
    phrase: str,
) -> None:
    card = seed_card(session_factory, "Usado")
    for index in range(count):
        seed_expense_for(session_factory, card.payment_method_id, f"Gasto {index}")
    before = take_snapshot(session_factory)

    result = vm.delete(card.id)

    assert result.ok is False
    assert result.message is not None
    assert "'Usado'" in result.message and phrase in result.message
    after = take_snapshot(session_factory)
    assert after == before and after.expense_count == count


# ------------------------------------------------------------- list_cards


def test_list_cards_empty(vm: CardManagementViewModel) -> None:
    assert vm.list_cards() == []


def test_list_cards_sorted_by_nickname_ignoring_case(
    vm: CardManagementViewModel, session_factory: SessionFactory
) -> None:
    for nickname in ("banana", "Cereja", "Abacate"):
        seed_card(session_factory, nickname, bank="B", closing_day=4, due_day=11)

    rows = vm.list_cards()

    assert all(isinstance(row, CardRow) for row in rows)
    assert [row.nickname for row in rows] == ["Abacate", "banana", "Cereja"]
    assert (rows[0].bank, rows[0].closing_day, rows[0].due_day) == ("B", 4, 11)


def test_list_cards_failure_raises_card_load_error(tmp_path: Path) -> None:
    """A database that was never migrated has no tables to read."""
    engine = create_db_engine(f"sqlite:///{tmp_path / 'unmigrated.db'}")
    try:
        broken = CardManagementViewModel(create_session_factory(engine))
        with pytest.raises(CardLoadError) as raised:
            broken.list_cards()
        assert str(raised.value) == "Não foi possível carregar os cartões."
    finally:
        engine.dispose()
