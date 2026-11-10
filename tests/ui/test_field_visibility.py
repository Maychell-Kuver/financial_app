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
from hypothesis import given, settings
from hypothesis import strategies as st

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


# ---------------------------------------------------------------------------
# Value-type selector visibility: pure function of total_installments.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("total_installments", [1, 2, 12])
@pytest.mark.parametrize("payment_method_type", ["card", "pix", "boleto", "cash"])
@pytest.mark.parametrize("requires_debtor", [True, False])
def test_value_type_visible_only_above_one_installment(
    total_installments: int, payment_method_type: str, requires_debtor: bool
) -> None:
    """show_value_type == (total_installments > 1) across the whole matrix (1.1, 1.2)."""
    visibility = compute_visibility(
        payment_method_type=payment_method_type,
        category_requires_debtor=requires_debtor,
        total_installments=total_installments,
    )

    assert visibility.show_value_type == (total_installments > 1)


def test_value_type_hidden_when_total_installments_omitted() -> None:
    """Calls without the new parameter keep the selector hidden (backward compat)."""
    visibility = compute_visibility("card", True)

    assert visibility.show_value_type is False


# Feature: installment-value-mode, Property 3: Visibilidade do seletor é função
# pura de total_installments
@settings(max_examples=100)
@given(
    total_installments=st.integers(min_value=1, max_value=1000),
    payment_method_type=st.sampled_from(["card", "pix", "boleto", "cash", "debit"]),
    requires_debtor=st.booleans(),
)
def test_property_value_type_visibility_is_pure_function_of_installments(
    total_installments: int, payment_method_type: str, requires_debtor: bool
) -> None:
    """**Validates: Requirements 1.1, 1.2, 8.2**"""
    first = compute_visibility(
        payment_method_type, requires_debtor, total_installments
    )
    second = compute_visibility(
        "pix", False, total_installments
    )

    assert first.show_value_type == (total_installments > 1)
    assert first.show_value_type == second.show_value_type
