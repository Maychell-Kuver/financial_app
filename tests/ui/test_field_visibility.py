"""Unit tests for ui.viewmodels.expense_form.compute_visibility.

compute_visibility is a pure function: given the selected payment method type
and whether the chosen category requires a debtor, it decides which optional
form fields the view reveals. No Qt, no DB — just the decision matrix.

Covers Requirement 4.2 (modality revealed only for card), 4.3 (modality hidden
otherwise), 4.4 (debtor revealed only when the category requires it) and 4.5
(the decision is a pure, Qt-free viewmodel function). The four tests span the
full matrix: payment method type (card vs non-card) × category.requires_debtor
(True vs False).
"""

import pytest

from ui.dto import FieldVisibility
from ui.viewmodels.expense_form import compute_visibility

# ---------------------------------------------------------------------------
# Full matrix: payment method type (card / non-card) × requires_debtor (T / F)
# ---------------------------------------------------------------------------


def test_card_requiring_debtor_shows_both_fields() -> None:
    """card + requires_debtor=True reveals modality and debtor (4.2, 4.4)."""
    visibility = compute_visibility(
        payment_method_type="card", category_requires_debtor=True
    )

    assert visibility == FieldVisibility(show_modality=True, show_debtor=True)


def test_card_not_requiring_debtor_shows_only_modality() -> None:
    """card + requires_debtor=False reveals modality, hides debtor (4.2, 4.4)."""
    visibility = compute_visibility(
        payment_method_type="card", category_requires_debtor=False
    )

    assert visibility == FieldVisibility(show_modality=True, show_debtor=False)


def test_non_card_requiring_debtor_shows_only_debtor() -> None:
    """pix + requires_debtor=True hides modality, reveals debtor (4.3, 4.4)."""
    visibility = compute_visibility(
        payment_method_type="pix", category_requires_debtor=True
    )

    assert visibility == FieldVisibility(show_modality=False, show_debtor=True)


def test_non_card_not_requiring_debtor_hides_both_fields() -> None:
    """boleto + requires_debtor=False hides modality and debtor (4.3, 4.4)."""
    visibility = compute_visibility(
        payment_method_type="boleto", category_requires_debtor=False
    )

    assert visibility == FieldVisibility(show_modality=False, show_debtor=False)


# ---------------------------------------------------------------------------
# Only 'card' turns on the modality selector — other non-card types stay off.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("payment_method_type", ["cash", "pix", "boleto"])
def test_only_card_type_shows_modality(payment_method_type: str) -> None:
    """No non-card type reveals the modality selector (4.3)."""
    visibility = compute_visibility(
        payment_method_type=payment_method_type, category_requires_debtor=False
    )

    assert visibility.show_modality is False
