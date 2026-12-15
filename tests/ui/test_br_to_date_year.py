"""br_to_date only accepts a four-digit year (DD/MM/YYYY).

Regression: "15/12/206" was saved as the year 206 and the record could not be
reached from the year selector (1900-2200).
"""

from datetime import date

import pytest

from ui.formatting import br_to_date


@pytest.mark.parametrize("text", ["15/12/206", "15/12/26", "15/12/6", "15/12/02026", "15/12/20266"])
def test_a_year_without_four_digits_is_rejected_naming_the_value(text: str) -> None:
    with pytest.raises(ValueError) as exc:
        br_to_date(text)

    message = str(exc.value)
    assert text in message
    assert "DD/MM/YYYY" in message


def test_a_four_digit_year_still_parses() -> None:
    assert br_to_date("15/12/2026") == date(2026, 12, 15)
