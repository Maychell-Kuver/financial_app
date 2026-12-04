"""VoucherManagementViewModel against a real migrated SQLite (voucher-card feature).

RED phase: the viewmodel, DTOs, repositories and tables do not exist yet.
The clock is injected (``TODAY``) so "current term" is deterministic.
Covers create/list/update (both edit modes)/delete, owner rules, duplicate
nicknames, linked-expense block and rollback (via SQLite triggers).
"""

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from db.session import create_db_engine, create_session_factory

from tests.ui.person_support import InducedFailure, seed_person
from tests.ui.voucher_support import (
    reset_voucher_tables,
    seed_expense_for,
    seed_voucher,
    take_voucher_snapshot,
)
from ui.dto import VoucherFormValues, VoucherOperationResult, VoucherRow
from ui.viewmodels.voucher_management import (
    VoucherLoadError,
    VoucherManagementViewModel,
)

SessionFactory = sessionmaker[Session]
TODAY = date(2026, 12, 15)


def _form(
    nickname: str = "Alelo",
    owner_id: int | None = 1,
    amount: str = "800,00",
    recharge_day: str = "5",
    valid_from: str = "12/2026",
) -> VoucherFormValues:
    return VoucherFormValues(nickname, owner_id, amount, recharge_day, valid_from)


@pytest.fixture
def vm(session_factory: SessionFactory) -> VoucherManagementViewModel:
    reset_voucher_tables(session_factory)
    return VoucherManagementViewModel(session_factory, today=lambda: TODAY)


@pytest.fixture
def owner(session_factory: SessionFactory, vm: VoucherManagementViewModel) -> int:
    return seed_person(session_factory, "Sueli")


# ---------------------------------------------------------------- create


def test_create_persists_method_voucher_owner_and_first_term(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    result = vm.create(_form(owner_id=owner))

    assert isinstance(result, VoucherOperationResult)
    assert result.ok is True and result.voucher_id is not None
    snap = take_voucher_snapshot(session_factory)
    assert [(r[1], r[2]) for r in snap.payment_methods] == [("Alelo", "voucher")]
    voucher = snap.vouchers[0]
    assert voucher[0] == result.voucher_id
    assert (voucher[1], voucher[2], voucher[3]) == (snap.payment_methods[0][0], owner, "Alelo")
    # (id, voucher_card_id, year, month, amount, day)
    assert snap.terms[0][1:] == (result.voucher_id, 2026, 12, 80_000, 5)


def test_create_trims_nickname_and_parses_amount_and_period(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    result = vm.create(_form("  Sodexo  ", owner, " R$ 1.234,56 ", " 31 ", " 01/2027 "))

    assert result.ok is True
    snap = take_voucher_snapshot(session_factory)
    assert snap.vouchers[0][3] == "Sodexo"
    assert snap.terms[0][2:] == (2027, 1, 123_456, 31)


# ------------------------------------------------------ owner rules


def test_create_rejects_a_debtor_as_owner(
    vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    debtor = seed_person(session_factory, "Devedor", type="debtor")
    before = take_voucher_snapshot(session_factory)

    result = vm.create(_form(owner_id=debtor))

    assert result.ok is False
    assert [e.field for e in result.field_errors] == ["owner"]
    assert take_voucher_snapshot(session_factory) == before


def test_create_rejects_an_inactive_member_as_owner(
    vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    inactive = seed_person(session_factory, "Inativo", active=False)
    before = take_voucher_snapshot(session_factory)

    result = vm.create(_form(owner_id=inactive))

    assert [e.field for e in result.field_errors] == ["owner"]
    assert take_voucher_snapshot(session_factory) == before


def test_create_rejects_an_unknown_owner_id(
    vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    result = vm.create(_form(owner_id=9999))

    assert [e.field for e in result.field_errors] == ["owner"]
    assert "9999" in result.field_errors[0].message


def test_list_owners_returns_only_active_members_sorted_by_name(
    vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    seed_person(session_factory, "Zilda")
    seed_person(session_factory, "Ana")
    seed_person(session_factory, "Devedor", type="debtor")
    seed_person(session_factory, "Inativa", active=False)

    assert [p.name for p in vm.list_owners()] == ["Ana", "Zilda"]


# ------------------------------------------------------------ validation


INVALID_FORMS = [
    pytest.param(_form(nickname=""), id="nickname-empty"),
    pytest.param(_form(nickname="x" * 51), id="nickname-51"),
    pytest.param(_form(amount="0"), id="amount-zero"),
    pytest.param(_form(amount="abc"), id="amount-text"),
    pytest.param(_form(recharge_day="0"), id="day-0"),
    pytest.param(_form(recharge_day="32"), id="day-32"),
    pytest.param(_form(valid_from="13/2026"), id="month-13"),
    pytest.param(_form(valid_from="12/26"), id="year-2-digits"),
]


@pytest.mark.parametrize("form", INVALID_FORMS)
def test_create_invalid_form_leaves_database_untouched(
    vm: VoucherManagementViewModel,
    session_factory: SessionFactory,
    owner: int,
    form: VoucherFormValues,
) -> None:
    before = take_voucher_snapshot(session_factory)

    result = vm.create(VoucherFormValues(form.nickname, owner, form.amount,
                                         form.recharge_day, form.valid_from))

    assert result.ok is False and result.field_errors and result.messages
    assert take_voucher_snapshot(session_factory) == before


@pytest.mark.parametrize("form", INVALID_FORMS)
def test_update_invalid_form_leaves_database_untouched(
    vm: VoucherManagementViewModel,
    session_factory: SessionFactory,
    owner: int,
    form: VoucherFormValues,
) -> None:
    voucher = seed_voucher(session_factory, "Original", owner)
    before = take_voucher_snapshot(session_factory)

    result = vm.update(
        voucher.id,
        VoucherFormValues(form.nickname, owner, form.amount, form.recharge_day, form.valid_from),
        "correct_current",
    )

    assert result.ok is False and result.field_errors
    assert take_voucher_snapshot(session_factory) == before


# ------------------------------------------------------------ duplicates


@pytest.mark.parametrize("typed", ["alelo", "ALELO", "  Alelo  "])
def test_create_duplicate_nickname_is_rejected(
    vm: VoucherManagementViewModel,
    session_factory: SessionFactory,
    owner: int,
    typed: str,
) -> None:
    seed_voucher(session_factory, "Alelo", owner)
    before = take_voucher_snapshot(session_factory)

    result = vm.create(_form(nickname=typed, owner_id=owner))

    assert result.ok is False
    assert f"Já existe uma forma de pagamento com o apelido '{typed}'." in result.messages
    assert take_voucher_snapshot(session_factory) == before


def test_update_to_another_vouchers_nickname_is_rejected(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    seed_voucher(session_factory, "Alelo", owner)
    other = seed_voucher(session_factory, "Sodexo", owner)
    before = take_voucher_snapshot(session_factory)

    result = vm.update(other.id, _form("ALELO", owner), "correct_current")

    assert result.ok is False
    assert "Já existe uma forma de pagamento com o apelido 'ALELO'." in result.messages
    assert take_voucher_snapshot(session_factory) == before


def test_update_keeping_own_nickname_is_not_a_duplicate(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    voucher = seed_voucher(session_factory, "Alelo", owner)

    assert vm.update(voucher.id, _form("Alelo", owner), "correct_current").ok is True


# ------------------------------------------- update: correct_current mode


def test_correct_current_edits_the_term_in_force_and_keeps_the_others(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    terms = ((2026, 6, 50_000, 3), (2026, 12, 80_000, 5), (2027, 3, 95_000, 8))
    voucher = seed_voucher(session_factory, "Alelo", owner, terms)

    result = vm.update(voucher.id, _form("Alelo", owner, "850,00", "7"), "correct_current")

    assert result.ok is True and result.voucher_id == voucher.id
    stored = [r[2:] for r in take_voucher_snapshot(session_factory).terms]
    assert stored == [(2026, 6, 50_000, 3), (2026, 12, 85_000, 7), (2027, 3, 95_000, 8)]


def test_correct_current_also_updates_nickname_owner_and_method_name(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    other = seed_person(session_factory, "Pai")
    voucher = seed_voucher(session_factory, "Alelo", owner)

    result = vm.update(voucher.id, _form("Sodexo", other), "correct_current")

    assert result.ok is True
    snap = take_voucher_snapshot(session_factory)
    assert (snap.vouchers[0][2], snap.vouchers[0][3]) == (other, "Sodexo")
    assert [r[1] for r in snap.payment_methods] == ["Sodexo"]


def test_correct_current_without_a_term_in_force_is_an_error(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    voucher = seed_voucher(session_factory, "Alelo", owner, ((2027, 3, 95_000, 8),))
    before = take_voucher_snapshot(session_factory)

    result = vm.update(voucher.id, _form("Alelo", owner), "correct_current")

    assert result.ok is False
    assert result.message is not None and "vigência" in result.message
    assert take_voucher_snapshot(session_factory) == before


# ------------------------------------------- update: new_from_month mode


def test_new_from_month_adds_a_term_and_keeps_the_old_one(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    voucher = seed_voucher(session_factory, "Alelo", owner)

    result = vm.update(
        voucher.id, _form("Alelo", owner, "900,00", "10", "01/2027"), "new_from_month"
    )

    assert result.ok is True
    stored = [r[2:] for r in take_voucher_snapshot(session_factory).terms]
    assert stored == [(2026, 12, 80_000, 5), (2027, 1, 90_000, 10)]


def test_new_from_month_in_an_existing_month_replaces_that_term(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    voucher = seed_voucher(session_factory, "Alelo", owner)

    result = vm.update(
        voucher.id, _form("Alelo", owner, "900,00", "10", "12/2026"), "new_from_month"
    )

    assert result.ok is True
    stored = [r[2:] for r in take_voucher_snapshot(session_factory).terms]
    assert stored == [(2026, 12, 90_000, 10)]


def test_new_from_month_accepts_a_past_month(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    voucher = seed_voucher(session_factory, "Alelo", owner)

    result = vm.update(
        voucher.id, _form("Alelo", owner, "700,00", "1", "01/2026"), "new_from_month"
    )

    assert result.ok is True
    # Snapshot rows come ordered by id (insertion), so sort by period here.
    periods = sorted(r[2:4] for r in take_voucher_snapshot(session_factory).terms)
    assert periods == [(2026, 1), (2026, 12)]


# ------------------------------------------------------- update: misc


def test_update_keeps_linked_expenses(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    voucher = seed_voucher(session_factory, "Alelo", owner)
    seed_expense_for(session_factory, voucher.payment_method_id)

    result = vm.update(voucher.id, _form("Renomeado", owner), "correct_current")

    assert result.ok is True
    assert take_voucher_snapshot(session_factory).expense_count == 1


def test_update_unknown_id_reports_the_id(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    before = take_voucher_snapshot(session_factory)

    result = vm.update(9999, _form(owner_id=owner), "correct_current")

    assert result.ok is False
    assert result.message is not None and "9999" in result.message
    assert take_voucher_snapshot(session_factory) == before


def test_update_rollback_keeps_previous_values(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    voucher = seed_voucher(session_factory, "Alelo", owner)
    before = take_voucher_snapshot(session_factory)

    with InducedFailure(session_factory, "UPDATE", "voucher_recharge_term"):
        result = vm.update(voucher.id, _form("Novo", owner, "1,00", "9"), "correct_current")

    assert result.ok is False and result.messages
    assert take_voucher_snapshot(session_factory) == before


# ------------------------------------------------------------- rollback


def test_create_rollback_leaves_no_orphan_rows(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    before = take_voucher_snapshot(session_factory)

    with InducedFailure(session_factory, "INSERT", "voucher_recharge_term"):
        result = vm.create(_form(owner_id=owner))

    assert result.ok is False and result.messages
    after = take_voucher_snapshot(session_factory)
    assert after == before
    assert after.payment_methods == [] and after.vouchers == []


# ---------------------------------------------------------------- delete


def test_delete_removes_terms_voucher_and_method(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    voucher = seed_voucher(session_factory, "Alelo", owner,
                           ((2026, 6, 50_000, 3), (2026, 12, 80_000, 5)))

    result = vm.delete(voucher.id)

    assert result.ok is True and result.voucher_id is None
    snap = take_voucher_snapshot(session_factory)
    assert snap.payment_methods == [] and snap.vouchers == [] and snap.terms == []


@pytest.mark.parametrize(
    ("count", "phrase"), [(1, "1 gasto vinculado"), (3, "3 gastos vinculados")]
)
def test_delete_blocked_by_linked_expenses(
    vm: VoucherManagementViewModel,
    session_factory: SessionFactory,
    owner: int,
    count: int,
    phrase: str,
) -> None:
    voucher = seed_voucher(session_factory, "Usado", owner)
    for index in range(count):
        seed_expense_for(session_factory, voucher.payment_method_id, f"Gasto {index}")
    before = take_voucher_snapshot(session_factory)

    result = vm.delete(voucher.id)

    assert result.ok is False
    assert result.message is not None
    assert "o vale 'Usado'" in result.message and phrase in result.message
    assert take_voucher_snapshot(session_factory) == before


def test_delete_unknown_id_reports_the_id(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    seed_voucher(session_factory, "Fica", owner)
    before = take_voucher_snapshot(session_factory)

    result = vm.delete(4242)

    assert result.ok is False
    assert result.message is not None and "4242" in result.message
    assert take_voucher_snapshot(session_factory) == before


def test_delete_rollback_keeps_everything(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    voucher = seed_voucher(session_factory, "Fica", owner)
    before = take_voucher_snapshot(session_factory)

    with InducedFailure(session_factory, "DELETE", "payment_method"):
        result = vm.delete(voucher.id)

    assert result.ok is False and result.messages
    assert take_voucher_snapshot(session_factory) == before


# ------------------------------------------------------------------ list


def test_list_vouchers_empty(vm: VoucherManagementViewModel) -> None:
    assert vm.list_vouchers() == []


def test_list_vouchers_sorted_by_nickname_ignoring_case(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    for nickname in ("banana", "Cereja", "Abacate"):
        seed_voucher(session_factory, nickname, owner)

    rows = vm.list_vouchers()

    assert all(isinstance(row, VoucherRow) for row in rows)
    assert [row.nickname for row in rows] == ["Abacate", "banana", "Cereja"]


def test_list_row_shows_owner_and_the_term_in_force_today(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    terms = ((2026, 6, 50_000, 3), (2026, 12, 80_000, 5), (2027, 3, 95_000, 8))
    voucher = seed_voucher(session_factory, "Alelo", owner, terms)

    row = vm.list_vouchers()[0]

    assert (row.id, row.payment_method_id) == (voucher.id, voucher.payment_method_id)
    assert (row.owner_id, row.owner_name) == (owner, "Sueli")
    assert (row.amount_centavos, row.recharge_day) == (80_000, 5)


def test_list_row_has_no_amount_when_no_term_started_yet(
    vm: VoucherManagementViewModel, session_factory: SessionFactory, owner: int
) -> None:
    seed_voucher(session_factory, "Alelo", owner, ((2027, 3, 95_000, 8),))

    row = vm.list_vouchers()[0]

    assert (row.amount_centavos, row.recharge_day) == (None, None)


def test_default_valid_from_text_is_the_current_month(
    vm: VoucherManagementViewModel,
) -> None:
    assert vm.default_valid_from() == "12/2026"


def test_list_vouchers_failure_raises_load_error(tmp_path: Path) -> None:
    """A database that was never migrated has no tables to read."""
    engine = create_db_engine(f"sqlite:///{tmp_path / 'unmigrated.db'}")
    try:
        broken = VoucherManagementViewModel(create_session_factory(engine))
        with pytest.raises(VoucherLoadError) as raised:
            broken.list_vouchers()
        assert str(raised.value) == "Não foi possível carregar os vales."
    finally:
        engine.dispose()
