"""Property tests for card form validation (card-management)."""

from hypothesis import given, settings
from hypothesis import strategies as st

from ui.dto import CardFormValues
from ui.viewmodels.card_validation import (
    BANK_MAX_LENGTH,
    NICKNAME_MAX_LENGTH,
    parse_day,
    validate_card_form,
    validate_text_field,
)

BOUNDARY_DAYS = st.sampled_from(["0", "1", "31", "32", " 1 ", " 31\t", "", "3.5", "-1", "+5"])
DAY_NUMBERS = st.integers(min_value=-5, max_value=40).map(str)
PADDED_NUMBERS = st.builds(
    lambda pad_l, n, pad_r: f"{pad_l}{n}{pad_r}",
    st.sampled_from(["", " ", "\t"]),
    DAY_NUMBERS,
    st.sampled_from(["", " ", "\n"]),
)
DAY_INPUTS = st.one_of(BOUNDARY_DAYS, DAY_NUMBERS, PADDED_NUMBERS, st.text())


def _is_valid_day(raw: str) -> bool:
    """Oracle: stripped text is ASCII digits only with value in 1..31."""
    text = raw.strip()
    if not (text.isascii() and text.isdigit()):
        return False
    return 1 <= int(text) <= 31


# Feature: card-management, Property 3: Análise do dia de fechamento e de vencimento
# **Validates: Requirements 2.3, 2.4, 2.5, 2.6**
@settings(max_examples=100)
@given(raw=DAY_INPUTS)
def test_parse_day_returns_int_iff_ascii_digits_between_1_and_31(raw: str) -> None:
    result = parse_day(raw)
    if _is_valid_day(raw):
        assert isinstance(result, int) and result == int(raw.strip())
    else:
        assert result is None


EXPECTED_TEXT_FORMAT = "texto não vazio de 1 a 50 caracteres"
BOUNDARY_TEXTS = st.sampled_from(
    ["", " ", "\t\n", "a", " a ", "a" * 50, "a" * 51, " " + "a" * 50 + " ", " " + "a" * 51 + " "]
)
SIZED_TEXTS = st.builds(
    lambda pad_l, n, pad_r: f"{pad_l}{'x' * n}{pad_r}",
    st.sampled_from(["", " ", "\t"]),
    st.integers(min_value=0, max_value=60),
    st.sampled_from(["", " ", "\n"]),
)
TEXT_INPUTS = st.one_of(BOUNDARY_TEXTS, SIZED_TEXTS, st.text(max_size=70))


def _is_valid_text(raw: str) -> bool:
    """Oracle: stripped length must be within 1..50."""
    return 1 <= len(raw.strip()) <= 50


# Feature: card-management, Property 5: Validação de texto (apelido e banco)
# **Validates: Requirements 2.1, 2.2**
@settings(max_examples=100)
@given(raw=TEXT_INPUTS)
def test_validate_text_field_accepts_iff_stripped_length_between_1_and_50(raw: str) -> None:
    for field, max_length in (("nickname", NICKNAME_MAX_LENGTH), ("bank", BANK_MAX_LENGTH)):
        error = validate_text_field(field, field, raw, max_length)
        if _is_valid_text(raw):
            assert error is None
        else:
            assert error is not None
            assert raw in error.message
            assert EXPECTED_TEXT_FORMAT in error.message


# Feature: card-management, Property 5: Validação de texto (apelido e banco)
# **Validates: Requirements 2.1, 2.2**
@settings(max_examples=100)
@given(nickname=TEXT_INPUTS, bank=TEXT_INPUTS)
def test_validate_card_form_text_errors_match_stripped_length_rule(
    nickname: str, bank: str
) -> None:
    card, errors = validate_card_form(CardFormValues(nickname, bank, "1", "1"))
    by_field = {error.field: error for error in errors}
    for field, raw in (("nickname", nickname), ("bank", bank)):
        if _is_valid_text(raw):
            assert field not in by_field
            continue
        assert field in by_field
        assert raw in by_field[field].message
        assert EXPECTED_TEXT_FORMAT in by_field[field].message
    assert (card is not None) == (not errors)
