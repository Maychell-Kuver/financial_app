"""normalize_name: the comparison key of catalog names typed by the user.

"acem", " ACÉM " and "Acém" must be the same key so the filter finds the product
and a typed name reuses the stored record instead of duplicating it.
"""

import pytest

from core.services.names import normalize_name


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Guisado de acém", "guisado de acem"),
        ("  ARROZ  ", "arroz"),
        ("Feijão", "feijao"),
        ("Pão Francês", "pao frances"),
        ("Ç", "c"),
        ("", ""),
        ("   ", ""),
    ],
)
def test_normalize_name(text: str, expected: str) -> None:
    assert normalize_name(text) == expected


def test_accent_and_case_variants_share_the_key() -> None:
    assert normalize_name("acem") == normalize_name(" ACÉM ") == normalize_name("Acém")


def test_inner_spaces_are_kept() -> None:
    assert normalize_name("leite  integral") == "leite  integral"
