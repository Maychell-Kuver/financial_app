from ui.viewmodels.card_management import CardManagementViewModel

"""Property tests for CardManagementViewModel (card-management).

RED phase of task 4.5: the viewmodel module does not exist yet, so collection
fails with ImportError. Tasks 4.6-4.13 append the other properties to this
file, reusing the strategies, helpers and fixture defined below.

Hypothesis reuses function-scoped fixtures across examples, so every example
starts with ``reset_card_tables`` (setup, not an assertion).
"""

from sqlalchemy.orm import Session, sessionmaker

import pytest
from hypothesis import HealthCheck, assume, given
from hypothesis import strategies as st

from tests.pbt import pbt_settings

from core.domain import Card
from db.repositories import (
    CardRepository,
    PaymentMethodRepository,
    RecordNotFoundError,
)
from tests.ui.card_support import (
    reset_card_tables,
    seed_card,
    seed_expense_for,
    take_snapshot,
)
from ui.dto import CardFormValues, CardOperationResult, CardRow
from ui.unit_of_work import unit_of_work
from ui.viewmodels.references import ReferenceDataViewModel

SessionFactory = sessionmaker[Session]

PROPERTY_SETTINGS = pbt_settings(
    100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)

# --- Reusable strategies (shared with properties 6-13) -----------------------

_TEXT_ALPHABET = st.characters(
    blacklist_categories=("Cs", "Cc"), blacklist_characters="\x00"
)
valid_text = st.text(_TEXT_ALPHABET, min_size=1, max_size=50)
valid_day = st.integers(min_value=1, max_value=31)


@st.composite
def card_specs(draw: st.DrawFn) -> tuple[str, str, int, int]:
    """One (nickname, bank, closing_day, due_day) with non-blank nickname and bank.

    Bank must be non-blank too, otherwise valid_forms() could build a form the
    viewmodel rightly rejects (Req 2.2) before duplicate/id checks run.
    """
    nickname = draw(valid_text.filter(lambda s: s.strip() == s and s != ""))
    bank = draw(valid_text.filter(lambda s: s.strip() != ""))
    return nickname, bank, draw(valid_day), draw(valid_day)


def _unique_by_casefold(
    specs: list[tuple[str, str, int, int]],
) -> bool:
    keys = [spec[0].casefold() for spec in specs]
    return len(keys) == len(set(keys))


# Distinct nicknames ignoring case; list order is the (shuffled) insert order.
card_sets = st.lists(card_specs(), min_size=0, max_size=8).filter(_unique_by_casefold)


# --- Reusable helpers --------------------------------------------------------


def seed_cards(
    session_factory: SessionFactory, specs: list[tuple[str, str, int, int]]
) -> list[Card]:
    """Insert every spec through seed_card, in the given order."""
    return [seed_card(session_factory, n, b, c, d) for n, b, c, d in specs]


def to_row(card: Card) -> CardRow:
    """Project a persisted Card onto the CardRow read model."""
    assert card.id is not None
    return CardRow(
        id=card.id,
        payment_method_id=card.payment_method_id,
        nickname=card.nickname,
        bank=card.bank,
        closing_day=card.closing_day,
        due_day=card.due_day,
    )


@pytest.fixture
def vm(session_factory: SessionFactory) -> CardManagementViewModel:
    return CardManagementViewModel(session_factory)


# Feature: card-management, Property 2: Listagem completa e ordenada
# **Validates: Requirements 1.1, 1.3, 6.11**
@PROPERTY_SETTINGS
@given(specs=card_sets)
def test_list_cards_is_complete_and_sorted(
    session_factory: SessionFactory,
    vm: CardManagementViewModel,
    specs: list[tuple[str, str, int, int]],
) -> None:
    reset_card_tables(session_factory)
    seeded = seed_cards(session_factory, specs)

    expected = sorted(
        (to_row(card) for card in seeded),
        key=lambda row: (row.nickname.casefold(), row.id),
    )
    assert vm.list_cards() == expected

    with unit_of_work(session_factory) as session:
        full = CardRepository(session).list_all_full()
    assert sorted(full, key=lambda c: c.id or 0) == sorted(
        seeded, key=lambda c: c.id or 0
    )
    if not specs:
        assert vm.list_cards() == [] and full == []


# --- Property 6 strategies ---------------------------------------------------

FIELD_ORDER = ("nickname", "bank", "closing_day", "due_day")

_ok_text = valid_text.filter(lambda s: s.strip() != "")
_bad_text = st.one_of(
    st.just(""),
    st.text(alphabet=" \t", min_size=1, max_size=10),
    st.integers(min_value=51, max_value=80).map(lambda n: "x" * n),
)
_ok_day = valid_day.map(str)
_bad_day = st.one_of(
    st.sampled_from(["", "   ", "0", "32", "-1", "abc", "1.5", "99999", "\u0663"]),
    st.integers(min_value=32, max_value=10_000).map(str),
    st.integers(min_value=-1000, max_value=0).map(str),
)


@st.composite
def forms_with_flags(draw: st.DrawFn) -> tuple[CardFormValues, tuple[bool, ...]]:
    """A form plus per-field 'is invalid' flags; at least one flag is True."""
    flags = draw(st.tuples(*[st.booleans()] * 4).filter(any))
    pick = lambda bad, ok, flag: draw(bad if flag else ok)  # noqa: E731
    form = CardFormValues(
        pick(_bad_text, _ok_text, flags[0]),
        pick(_bad_text, _ok_text, flags[1]),
        pick(_bad_day, _ok_day, flags[2]),
        pick(_bad_day, _ok_day, flags[3]),
    )
    return form, flags


def _assert_one_error_per_invalid_field(
    result: CardOperationResult, flags: tuple[bool, ...]
) -> None:
    expected = [name for name, bad in zip(FIELD_ORDER, flags) if bad]
    assert result.ok is False
    assert [e.field for e in result.field_errors] == expected


# Feature: card-management, Property 6: Um erro por campo inválido e banco intacto
# **Validates: Requirements 2.7, 2.10, 3.6, 4.7**
@PROPERTY_SETTINGS
@given(case=forms_with_flags(), existing=card_sets)
def test_invalid_fields_yield_one_error_each_and_db_untouched(
    session_factory: SessionFactory,
    vm: CardManagementViewModel,
    case: tuple[CardFormValues, tuple[bool, ...]],
    existing: list[tuple[str, str, int, int]],
) -> None:
    reset_card_tables(session_factory)
    form, flags = case
    seeded = seed_cards(session_factory, existing)
    seed_card(session_factory, "AlvoDeEdicao-\u00e7")
    before = take_snapshot(session_factory)

    created = vm.create(form)
    _assert_one_error_per_invalid_field(created, flags)
    assert take_snapshot(session_factory) == before

    with unit_of_work(session_factory) as session:
        target = next(
            c for c in CardRepository(session).list_all_full()
            if c.nickname == "AlvoDeEdicao-\u00e7"
        )
    updated = vm.update(target.id, form)
    _assert_one_error_per_invalid_field(updated, flags)
    assert take_snapshot(session_factory) == before
    assert len(seeded) == len(existing)


# --- Property 7 strategies ---------------------------------------------------

_padding = st.text(alphabet=" \t", min_size=0, max_size=5)
_trimmed_text = valid_text.filter(lambda s: s.strip() == s and s != "")


@st.composite
def padded_valid_forms(draw: st.DrawFn) -> tuple[CardFormValues, str, str]:
    """A valid form with whitespace around nickname/bank, plus the trimmed pair."""
    nickname, bank = draw(_trimmed_text), draw(_trimmed_text)
    form = CardFormValues(
        draw(_padding) + nickname + draw(_padding),
        draw(_padding) + bank + draw(_padding),
        str(draw(valid_day)),
        str(draw(valid_day)),
    )
    return form, nickname, bank


# Feature: card-management, Property 7: Trim na gravação
# **Validates: Requirements 2.9, 3.1**
@PROPERTY_SETTINGS
@given(case=padded_valid_forms())
def test_create_persists_trimmed_nickname_and_bank(
    session_factory: SessionFactory,
    vm: CardManagementViewModel,
    case: tuple[CardFormValues, str, str],
) -> None:
    reset_card_tables(session_factory)
    form, nickname, bank = case

    result = vm.create(form)

    assert result.ok is True
    snapshot = take_snapshot(session_factory)
    assert len(snapshot.cards) == 1
    card = snapshot.cards[0]
    assert (card.nickname, card.bank) == (nickname, bank)
    assert card.closing_day == int(form.closing_day)
    assert card.due_day == int(form.due_day)
    assert [name for _, name, _ in snapshot.payment_methods] == [nickname]


# --- Property 8 --------------------------------------------------------------


@st.composite
def valid_forms(draw: st.DrawFn) -> CardFormValues:
    """A valid form whose nickname/bank are already trimmed."""
    nickname, bank, closing, due = draw(card_specs())
    return CardFormValues(nickname, bank, str(closing), str(due))


# Feature: card-management, Property 8: Criação grava forma de pagamento e cartão consistentes
# **Validates: Requirements 3.1, 8.1**
@PROPERTY_SETTINGS
@given(form=valid_forms())
def test_create_writes_consistent_payment_method_and_card(
    session_factory: SessionFactory,
    vm: CardManagementViewModel,
    form: CardFormValues,
) -> None:
    reset_card_tables(session_factory)

    result = vm.create(form)

    assert result.ok is True
    assert result.card_id is not None
    snapshot = take_snapshot(session_factory)
    methods = [m for m in snapshot.payment_methods if m[2] == "card"]
    assert len(snapshot.payment_methods) == 1 and len(methods) == 1
    method_id, method_name, _ = methods[0]
    assert method_name == form.nickname
    assert len(snapshot.cards) == 1
    assert snapshot.cards[0].id == result.card_id
    assert snapshot.cards[0].payment_method_id == method_id

    with unit_of_work(session_factory) as session:
        reference = ReferenceDataViewModel(session)
        listed = [r for r in reference.payment_methods() if r.name == form.nickname]
        cards = reference.cards()
    assert [(r.id, r.type) for r in listed] == [(method_id, "card")]
    assert [(c.payment_method_id, c.due_day) for c in cards] == [
        (method_id, int(form.due_day))
    ]


# --- Property 9 strategies ---------------------------------------------------

_TARGET_NICKNAME = "AlvoDeEdicao-\u00e7"
_case_variations = st.sampled_from(
    [str.swapcase, str.upper, str.lower, str.casefold, lambda s: s]
)


@st.composite
def duplicate_cases(draw: st.DrawFn) -> tuple[tuple[str, str, int, int], str]:
    """An existing card spec plus a typed variation that must count as duplicate."""
    spec = draw(card_specs().filter(lambda s: s[0].casefold() != _TARGET_NICKNAME.casefold()))
    varied = draw(_case_variations)(spec[0])
    typed = draw(_padding) + varied + draw(_padding)
    # Case mapping may change length/casefold (e.g. special Unicode); keep valid ones.
    assume(typed.strip().casefold() == spec[0].casefold())
    assume(len(typed.strip()) <= 50)
    return spec, typed


def _assert_duplicate_rejected(result: CardOperationResult, typed: str) -> None:
    expected = f"Já existe uma forma de pagamento com o apelido '{typed}'."
    assert result.ok is False
    assert [(e.field, e.message) for e in result.field_errors] == [
        ("nickname", expected)
    ]


# Feature: card-management, Property 9: Duplicidade de apelido sem distinção de caixa
# **Validates: Requirements 3.3, 4.4**
@PROPERTY_SETTINGS
@given(case=duplicate_cases(), other=valid_forms())
def test_duplicate_nickname_is_rejected_ignoring_case_and_padding(
    session_factory: SessionFactory,
    vm: CardManagementViewModel,
    case: tuple[tuple[str, str, int, int], str],
    other: CardFormValues,
) -> None:
    reset_card_tables(session_factory)
    spec, typed = case
    seed_card(session_factory, *spec)
    seed_card(session_factory, _TARGET_NICKNAME)
    before = take_snapshot(session_factory)

    created = vm.create(CardFormValues(typed, other.bank, other.closing_day, other.due_day))
    _assert_duplicate_rejected(created, typed)
    assert take_snapshot(session_factory) == before

    with unit_of_work(session_factory) as session:
        target = next(
            c for c in CardRepository(session).list_all_full()
            if c.nickname == _TARGET_NICKNAME
        )
    updated = vm.update(
        target.id, CardFormValues(typed, other.bank, other.closing_day, other.due_day)
    )
    _assert_duplicate_rejected(updated, typed)
    assert take_snapshot(session_factory) == before


# --- Property 10 strategies and helpers --------------------------------------


@st.composite
def edit_cases(
    draw: st.DrawFn,
) -> tuple[list[tuple[str, str, int, int]], CardFormValues, bool, int]:
    """(cards, edit form for cards[0], keeps_nickname, expense_count).

    cards[0] is the edit target; the edited nickname never collides (casefold)
    with another card, so the edit is always valid.
    """
    cards = draw(card_sets.filter(lambda c: len(c) >= 1))
    target, others = cards[0], cards[1:]
    keeps = draw(st.booleans())
    nickname = target[0] if keeps else draw(card_specs())[0]
    taken = {spec[0].casefold() for spec in others}
    assume(nickname.casefold() not in taken)
    _, _, closing, due = draw(card_specs())
    # Trimmed bank: the viewmodel trims on save (Req 2.9) and Property 10
    # compares the persisted bank against the raw form value.
    bank = draw(_trimmed_text)
    form = CardFormValues(nickname, bank, str(closing), str(due))
    return cards, form, keeps, draw(st.integers(min_value=0, max_value=3))


def _expense_links(session_factory: SessionFactory) -> list[tuple[int, int, int]]:
    """(id, payment_method_id, total_amount) of every expense, ordered by id."""
    from db.models import Expense as ExpenseRow

    with unit_of_work(session_factory) as session:
        rows = session.query(
            ExpenseRow.id, ExpenseRow.payment_method_id, ExpenseRow.total_amount
        ).order_by(ExpenseRow.id)
        return [tuple(row) for row in rows]  # type: ignore[misc]


def _method_name(snapshot_methods: list[tuple[int, str, str]], method_id: int) -> str:
    return next(name for mid, name, _ in snapshot_methods if mid == method_id)


# Feature: card-management, Property 10: Edição atualiza o cartão e a forma de pagamento sem tocar nos gastos
# **Validates: Requirements 4.2, 4.3, 4.5, 4.9, 6.1, 6.6, 8.5, 8.7**
@PROPERTY_SETTINGS
@given(case=edit_cases())
def test_update_changes_card_and_method_without_touching_expenses(
    session_factory: SessionFactory,
    vm: CardManagementViewModel,
    case: tuple[list[tuple[str, str, int, int]], CardFormValues, bool, int],
) -> None:
    reset_card_tables(session_factory)
    specs, form, keeps, expense_count = case
    seeded = seed_cards(session_factory, specs)
    target, others = seeded[0], seeded[1:]
    for index in range(expense_count):
        seed_expense_for(session_factory, target.payment_method_id, f"Compra {index}")
    before = take_snapshot(session_factory)
    expenses_before = _expense_links(session_factory)

    result = vm.update(target.id, form)

    assert result.ok is True and result.field_errors == ()
    after = take_snapshot(session_factory)
    edited = next(c for c in after.cards if c.id == target.id)
    assert (edited.nickname, edited.bank) == (form.nickname, form.bank)
    assert (edited.closing_day, edited.due_day) == (
        int(form.closing_day),
        int(form.due_day),
    )
    assert edited.payment_method_id == target.payment_method_id
    assert _method_name(after.payment_methods, edited.payment_method_id) == form.nickname
    if keeps:
        assert _method_name(
            after.payment_methods, edited.payment_method_id
        ) == _method_name(before.payment_methods, target.payment_method_id)
    assert [c for c in after.cards if c.id != target.id] == sorted(
        others, key=lambda c: c.id or 0
    )
    assert _expense_links(session_factory) == expenses_before
    assert len(expenses_before) == expense_count

    with unit_of_work(session_factory) as session:
        reference = ReferenceDataViewModel(session)
        names = [r.name for r in reference.payment_methods()]
        due_days = {c.payment_method_id: c.due_day for c in reference.cards()}
    assert form.nickname in names
    if not keeps and form.nickname != target.nickname:
        assert target.nickname not in names or target.nickname in {
            s[0] for s in specs[1:]
        }
    assert due_days[target.payment_method_id] == int(form.due_day)


# --- Property 11 strategies --------------------------------------------------


@st.composite
def delete_cases(
    draw: st.DrawFn,
) -> tuple[list[tuple[str, str, int, int]], int]:
    """(cards, index of the card to delete); at least one card, none has expenses."""
    cards = draw(card_sets.filter(lambda c: len(c) >= 1))
    return cards, draw(st.integers(min_value=0, max_value=len(cards) - 1))


# Feature: card-management, Property 11: Exclusão de cartão sem gastos
# **Validates: Requirements 5.3, 6.4, 6.9, 8.6**
@PROPERTY_SETTINGS
@given(case=delete_cases())
def test_delete_card_without_expenses_removes_card_and_method_only(
    session_factory: SessionFactory,
    vm: CardManagementViewModel,
    case: tuple[list[tuple[str, str, int, int]], int],
) -> None:
    reset_card_tables(session_factory)
    specs, index = case
    seeded = seed_cards(session_factory, specs)
    target = seeded[index]
    before = take_snapshot(session_factory)

    result = vm.delete(target.id)

    assert result.ok is True
    after = take_snapshot(session_factory)
    assert [c for c in after.cards if c.id == target.id] == []
    assert target.payment_method_id not in [m[0] for m in after.payment_methods]
    assert after.cards == [c for c in before.cards if c.id != target.id]
    assert after.payment_methods == [
        m for m in before.payment_methods if m[0] != target.payment_method_id
    ]

    with unit_of_work(session_factory) as session:
        assert CardRepository(session).get(target.id) is None
        reference = ReferenceDataViewModel(session)
        listed_ids = [r.id for r in reference.payment_methods()]
        card_method_ids = [c.payment_method_id for c in reference.cards()]
    assert target.payment_method_id not in listed_ids
    assert target.payment_method_id not in card_method_ids
    assert sorted(card_method_ids) == sorted(
        c.payment_method_id for c in seeded if c.id != target.id
    )


# --- Property 12 strategies --------------------------------------------------


@st.composite
def blocked_delete_cases(
    draw: st.DrawFn,
) -> tuple[list[tuple[str, str, int, int]], int, int]:
    """(cards, index of the card to delete, n >= 1 linked expenses)."""
    cards = draw(card_sets.filter(lambda c: len(c) >= 1))
    index = draw(st.integers(min_value=0, max_value=len(cards) - 1))
    return cards, index, draw(st.integers(min_value=1, max_value=5))


# Feature: card-management, Property 12: Exclusão bloqueada por gastos vinculados
# **Validates: Requirements 5.6**
@PROPERTY_SETTINGS
@given(case=blocked_delete_cases())
def test_delete_card_with_linked_expenses_is_blocked_and_db_untouched(
    session_factory: SessionFactory,
    vm: CardManagementViewModel,
    case: tuple[list[tuple[str, str, int, int]], int, int],
) -> None:
    reset_card_tables(session_factory)
    specs, index, expense_count = case
    seeded = seed_cards(session_factory, specs)
    target = seeded[index]
    for number in range(expense_count):
        seed_expense_for(session_factory, target.payment_method_id, f"Compra {number}")
    before = take_snapshot(session_factory)
    expenses_before = _expense_links(session_factory)

    result = vm.delete(target.id)

    assert result.ok is False
    assert result.message is not None
    assert target.nickname in result.message
    assert str(expense_count) in result.message
    assert take_snapshot(session_factory) == before
    assert _expense_links(session_factory) == expenses_before
    assert len(expenses_before) == expense_count


# --- Property 13 strategies --------------------------------------------------


@st.composite
def missing_id_cases(
    draw: st.DrawFn,
) -> tuple[list[tuple[str, str, int, int]], int]:
    """(cards, an id guaranteed to be absent from cards AND payment methods)."""
    cards = draw(card_sets)
    # Seeded ids are small and sequential; anything above the bound is unused
    # (the tables are reset first, so autoincrement restarts from low values).
    return cards, draw(st.integers(min_value=len(cards) + 1000, max_value=10**9))


def _assert_not_found_with_id(error: pytest.ExceptionInfo[RecordNotFoundError], missing_id: int) -> None:
    assert str(missing_id) in str(error.value)


# Feature: card-management, Property 13: Identificadores inexistentes
# **Validates: Requirements 4.6, 5.7, 6.2, 6.5, 6.7, 6.10**
@PROPERTY_SETTINGS
@given(case=missing_id_cases(), form=valid_forms())
def test_missing_ids_fail_with_id_in_message_and_db_untouched(
    session_factory: SessionFactory,
    vm: CardManagementViewModel,
    case: tuple[list[tuple[str, str, int, int]], int],
    form: CardFormValues,
) -> None:
    reset_card_tables(session_factory)
    specs, missing_id = case
    seeded = seed_cards(session_factory, specs)
    assert missing_id not in {c.id for c in seeded}
    assert missing_id not in {c.payment_method_id for c in seeded}
    before = take_snapshot(session_factory)

    for result in (vm.update(missing_id, form), vm.delete(missing_id)):
        assert result.ok is False
        assert result.message is not None
        assert str(missing_id) in result.message
        assert take_snapshot(session_factory) == before

    _assert_repositories_raise_not_found(session_factory, missing_id, form)
    assert take_snapshot(session_factory) == before


def _assert_repositories_raise_not_found(
    session_factory: SessionFactory, missing_id: int, form: CardFormValues
) -> None:
    ghost = Card(
        id=missing_id,
        payment_method_id=missing_id,
        nickname=form.nickname,
        bank=form.bank,
        closing_day=int(form.closing_day),
        due_day=int(form.due_day),
    )
    with unit_of_work(session_factory) as session:
        cards, methods = CardRepository(session), PaymentMethodRepository(session)
        with pytest.raises(RecordNotFoundError) as card_update:
            cards.update(ghost)
        with pytest.raises(RecordNotFoundError) as card_delete:
            cards.delete(missing_id)
        with pytest.raises(RecordNotFoundError) as method_update:
            methods.update_name(missing_id, form.nickname)
        with pytest.raises(RecordNotFoundError) as method_delete:
            methods.delete(missing_id)
    for error in (card_update, card_delete, method_update, method_delete):
        _assert_not_found_with_id(error, missing_id)
