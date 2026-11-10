from ui.viewmodels.card_validation import parse_day, validate_card_form, NICKNAME_MAX_LENGTH

import pytest
from hypothesis import given, strategies as st

from ui.dto import CardFormValues

DAY_FORMAT = "inteiro de 1 a 31"
TEXT_FORMAT = "texto não vazio de 1 a 50 caracteres"


def _form(nickname="Nubank", bank="Nu", closing="3", due="10") -> CardFormValues:
    return CardFormValues(nickname, bank, closing, due)


# --- parse_day -------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [("1", 1), ("31", 31), (" 15 ", 15), ("07", 7)])
def test_parse_day_accepts_valid_days(raw: str, expected: int) -> None:
    assert parse_day(raw) == expected


@pytest.mark.parametrize(
    "raw", ["0", "32", "", "   ", "3.5", "-1", "+5", "abc", "1_0", "٣", "99999999999"]
)
def test_parse_day_rejects_invalid_days(raw: str) -> None:
    assert parse_day(raw) is None


@given(st.integers(min_value=1, max_value=31))
def test_parse_day_roundtrips_valid_range(n: int) -> None:
    assert parse_day(str(n)) == n


@given(st.one_of(st.integers(max_value=0), st.integers(min_value=32)))
def test_parse_day_rejects_out_of_range(n: int) -> None:
    assert parse_day(str(n)) is None


# --- dias em validate_card_form -------------------------------------------

@pytest.mark.parametrize("raw", ["0", "32", "", "3.5", "-1", "+5", "abc"])
@pytest.mark.parametrize("field", ["closing_day", "due_day"])
def test_invalid_day_yields_format_message(field: str, raw: str) -> None:
    kwargs = {"closing": raw} if field == "closing_day" else {"due": raw}
    card, errors = validate_card_form(_form(**kwargs))
    assert card is None
    assert [e.field for e in errors] == [field]
    assert DAY_FORMAT in errors[0].message
    assert f"'{raw}'" in errors[0].message


@pytest.mark.parametrize("raw", ["1", "31"])
def test_boundary_days_are_accepted(raw: str) -> None:
    card, errors = validate_card_form(_form(closing=raw, due=raw))
    assert errors == ()
    assert card is not None
    assert (card.closing_day, card.due_day) == (int(raw), int(raw))


# --- apelido e banco ------------------------------------------------------

@pytest.mark.parametrize("field", ["nickname", "bank"])
@pytest.mark.parametrize("raw", ["", "   ", "x" * (NICKNAME_MAX_LENGTH + 1)])
def test_invalid_text_field_is_rejected(field: str, raw: str) -> None:
    kwargs = {"nickname": raw} if field == "nickname" else {"bank": raw}
    card, errors = validate_card_form(_form(**kwargs))
    assert card is None
    assert [e.field for e in errors] == [field]
    assert TEXT_FORMAT in errors[0].message
    assert raw in errors[0].message


@pytest.mark.parametrize("field", ["nickname", "bank"])
def test_fifty_chars_accepted(field: str) -> None:
    raw = "x" * NICKNAME_MAX_LENGTH
    kwargs = {"nickname": raw} if field == "nickname" else {"bank": raw}
    card, errors = validate_card_form(_form(**kwargs))
    assert errors == ()
    assert card is not None
    assert getattr(card, field) == raw


def test_values_are_trimmed_when_valid() -> None:
    card, errors = validate_card_form(_form(nickname="  Nubank ", bank=" Nu\t"))
    assert errors == ()
    assert card is not None
    assert (card.nickname, card.bank) == ("Nubank", "Nu")


@given(st.text(max_size=80))
def test_text_accepted_iff_stripped_length_in_range(raw: str) -> None:
    card, errors = validate_card_form(_form(nickname=raw))
    valid = 1 <= len(raw.strip()) <= NICKNAME_MAX_LENGTH
    if valid:
        assert errors == ()
        assert card is not None and card.nickname == raw.strip()
    else:
        assert card is None
        assert [e.field for e in errors] == ["nickname"]
        assert raw in errors[0].message
        assert TEXT_FORMAT in errors[0].message


# --- vários erros ---------------------------------------------------------

def test_all_invalid_yields_one_error_per_field_in_order() -> None:
    card, errors = validate_card_form(CardFormValues("", " ", "0", "32"))
    assert card is None
    assert [e.field for e in errors] == ["nickname", "bank", "closing_day", "due_day"]


@given(
    st.tuples(st.booleans(), st.booleans(), st.booleans(), st.booleans()).filter(
        lambda flags: not all(flags)
    )
)
def test_one_error_per_invalid_field_in_order(flags: tuple[bool, ...]) -> None:
    good = ("Nubank", "Nu", "3", "10")
    bad = ("", "", "0", "32")
    values = [g if ok else b for ok, g, b in zip(flags, good, bad)]
    card, errors = validate_card_form(CardFormValues(*values))
    order = ["nickname", "bank", "closing_day", "due_day"]
    assert card is None
    assert [e.field for e in errors] == [f for f, ok in zip(order, flags) if not ok]
