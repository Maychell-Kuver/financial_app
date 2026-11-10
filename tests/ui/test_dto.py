"""Unit tests for ui.dto — read DTOs consumed by the viewmodels.

Covers Requirement 2.4 (views depend only on viewmodels/DTOs, never Qt) and
Requirement 3.3 (reference lists exposed as plain DTOs ready for the view).
These dataclasses are pure data: the reference/preview/row DTOs are frozen
(immutable), while ``ExpenseDraft`` is a mutable input gathered by the form.
No Qt imports allowed.
"""

from dataclasses import FrozenInstanceError
from datetime import date

import pytest

from ui.dto import (
    CardRef,
    CategoryRef,
    ExpenseDraft,
    ExpenseRow,
    FieldVisibility,
    InstallmentPreview,
    InstallmentPreviewLine,
    InstallmentRow,
    PaymentMethodRef,
    PersonRef,
    SaveResult,
)

# ---------------------------------------------------------------------------
# Reference DTOs (Req 3.3)
# ---------------------------------------------------------------------------


def test_person_ref_holds_id_and_name() -> None:
    """PersonRef carries the id and display name of a person."""
    ref = PersonRef(id=1, name="Alice")
    assert (ref.id, ref.name) == (1, "Alice")


def test_person_ref_is_frozen() -> None:
    """PersonRef is immutable: assigning a field raises."""
    ref = PersonRef(id=1, name="Alice")
    with pytest.raises(FrozenInstanceError):
        ref.name = "Bob"  # type: ignore[misc]


def test_category_ref_carries_requires_debtor_flag() -> None:
    """CategoryRef exposes the requires_debtor flag for field visibility."""
    ref = CategoryRef(id=3, name="Lazer", requires_debtor=True)
    assert (ref.id, ref.name, ref.requires_debtor) == (3, "Lazer", True)


def test_category_ref_is_frozen() -> None:
    """CategoryRef is immutable."""
    ref = CategoryRef(id=3, name="Lazer", requires_debtor=True)
    with pytest.raises(FrozenInstanceError):
        ref.requires_debtor = False  # type: ignore[misc]


def test_payment_method_ref_carries_type() -> None:
    """PaymentMethodRef exposes the payment method type string."""
    ref = PaymentMethodRef(id=2, name="Cartão Nubank", type="card")
    assert (ref.id, ref.name, ref.type) == (2, "Cartão Nubank", "card")


def test_payment_method_ref_is_frozen() -> None:
    """PaymentMethodRef is immutable."""
    ref = PaymentMethodRef(id=2, name="Pix", type="pix")
    with pytest.raises(FrozenInstanceError):
        ref.type = "cash"  # type: ignore[misc]


def test_card_ref_carries_payment_method_and_due_day() -> None:
    """CardRef links a card to its payment method and billing due day."""
    ref = CardRef(id=5, nickname="Nubank Roxo", payment_method_id=2, due_day=10, closing_day=3)
    assert (ref.id, ref.nickname, ref.payment_method_id, ref.due_day) == (
        5,
        "Nubank Roxo",
        2,
        10,
    )


def test_card_ref_is_frozen() -> None:
    """CardRef is immutable."""
    ref = CardRef(id=5, nickname="Nubank Roxo", payment_method_id=2, due_day=10, closing_day=3)
    with pytest.raises(FrozenInstanceError):
        ref.due_day = 15  # type: ignore[misc]


# ---------------------------------------------------------------------------
# FieldVisibility (Req 4.5 support)
# ---------------------------------------------------------------------------


def test_field_visibility_holds_both_flags() -> None:
    """FieldVisibility carries the modality and debtor visibility flags."""
    visibility = FieldVisibility(show_modality=True, show_debtor=False)
    assert (visibility.show_modality, visibility.show_debtor) == (True, False)


def test_field_visibility_is_frozen() -> None:
    """FieldVisibility is immutable."""
    visibility = FieldVisibility(show_modality=True, show_debtor=False)
    with pytest.raises(FrozenInstanceError):
        visibility.show_debtor = True  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Installment preview DTOs (Req 5 support)
# ---------------------------------------------------------------------------


def test_installment_preview_line_holds_number_amount_and_date() -> None:
    """A preview line carries its ordinal, centavos amount and due date."""
    line = InstallmentPreviewLine(
        number=1, amount_centavos=10_000, due_date=date(2026, 10, 10)
    )
    assert (line.number, line.amount_centavos, line.due_date) == (
        1,
        10_000,
        date(2026, 10, 10),
    )


def test_installment_preview_line_is_frozen() -> None:
    """A preview line is immutable."""
    line = InstallmentPreviewLine(
        number=1, amount_centavos=10_000, due_date=date(2026, 10, 10)
    )
    with pytest.raises(FrozenInstanceError):
        line.amount_centavos = 20_000  # type: ignore[misc]


def test_installment_preview_valid_holds_lines_and_summary() -> None:
    """A valid preview carries its lines tuple and a summary string."""
    line = InstallmentPreviewLine(
        number=1, amount_centavos=10_000, due_date=date(2026, 10, 10)
    )
    preview = InstallmentPreview(
        valid=True, lines=(line,), summary="1x de R$ 100,00 — 1ª em 10/10/2026"
    )
    assert preview.valid is True
    assert preview.lines == (line,)
    assert preview.summary == "1x de R$ 100,00 — 1ª em 10/10/2026"


def test_installment_preview_invalid_carries_reason_and_empty_lines() -> None:
    """An invalid preview marks valid=False with a human-readable reason."""
    preview = InstallmentPreview(valid=False, lines=(), summary="Valor inválido: 0")
    assert preview.valid is False
    assert preview.lines == ()
    assert preview.summary == "Valor inválido: 0"


def test_installment_preview_is_frozen() -> None:
    """InstallmentPreview is immutable."""
    preview = InstallmentPreview(valid=True, lines=(), summary="")
    with pytest.raises(FrozenInstanceError):
        preview.valid = False  # type: ignore[misc]


# ---------------------------------------------------------------------------
# ExpenseRow (Req 8.2)
# ---------------------------------------------------------------------------


def test_expense_row_carries_display_fields() -> None:
    """ExpenseRow carries resolved labels ready for the table."""
    row = ExpenseRow(
        name="Airbnb",
        amount_display="R$ 1.234,56",
        payment_method_label="Cartão Nubank",
        category_label="Viagem",
        installments=12,
        is_debtor_part=True,
    )
    assert row.name == "Airbnb"
    assert row.amount_display == "R$ 1.234,56"
    assert row.payment_method_label == "Cartão Nubank"
    assert row.category_label == "Viagem"
    assert row.installments == 12
    assert row.is_debtor_part is True


def test_expense_row_is_frozen() -> None:
    """ExpenseRow is immutable."""
    row = ExpenseRow(
        name="Airbnb",
        amount_display="R$ 1.234,56",
        payment_method_label="Cartão Nubank",
        category_label="Viagem",
        installments=12,
        is_debtor_part=True,
    )
    with pytest.raises(FrozenInstanceError):
        row.name = "Outro"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# InstallmentRow (Req 8.3) — installment-centric listing
# ---------------------------------------------------------------------------


def test_installment_row_carries_period_display_fields() -> None:
    """InstallmentRow carries the expense name, plan position, amount and status."""
    row = InstallmentRow(
        name="Airbnb",
        installment_label="4/12",
        amount_display="R$ 41,67",
        due_date_display="10/01/2027",
        payment_method_label="Nubank",
        category_label="Viagem",
        status="Pendente",
    )
    assert row.name == "Airbnb"
    assert row.installment_label == "4/12"
    assert row.amount_display == "R$ 41,67"
    assert row.due_date_display == "10/01/2027"
    assert row.payment_method_label == "Nubank"
    assert row.category_label == "Viagem"
    assert row.status == "Pendente"


def test_installment_row_is_frozen() -> None:
    """InstallmentRow is immutable."""
    row = InstallmentRow(
        name="Airbnb",
        installment_label="4/12",
        amount_display="R$ 41,67",
        due_date_display="10/01/2027",
        payment_method_label="Nubank",
        category_label="Viagem",
        status="Pendente",
    )
    with pytest.raises(FrozenInstanceError):
        row.status = "Pago"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# ExpenseDraft (Req 4/6 input) — mutable by design
# ---------------------------------------------------------------------------


def _minimal_draft() -> ExpenseDraft:
    """Build a draft with the minimum fields a non-split expense needs."""
    return ExpenseDraft(
        name="Mercado",
        total_amount=10_000,
        ref_month=10,
        ref_year=2026,
        person_id=1,
        category_id=2,
        payment_method_id=3,
        payment_method_type="pix",
        total_installments=1,
        purchase_date=date(2026, 10, 1),
        user_due_date=None,
        modality=None,
        debtor_id=None,
        split=False,
        split_debtor_ids=[],
        card=None,
    )


def test_expense_draft_holds_all_input_fields() -> None:
    """ExpenseDraft gathers every converted form field."""
    draft = _minimal_draft()
    assert draft.name == "Mercado"
    assert draft.total_amount == 10_000
    assert draft.ref_month == 10
    assert draft.ref_year == 2026
    assert draft.person_id == 1
    assert draft.category_id == 2
    assert draft.payment_method_id == 3
    assert draft.payment_method_type == "pix"
    assert draft.total_installments == 1
    assert draft.purchase_date == date(2026, 10, 1)
    assert draft.user_due_date is None
    assert draft.modality is None
    assert draft.debtor_id is None
    assert draft.split is False
    assert draft.split_debtor_ids == []
    assert draft.card is None


def test_expense_draft_is_mutable() -> None:
    """ExpenseDraft is a mutable input: the form updates fields in place."""
    draft = _minimal_draft()
    draft.total_installments = 12
    draft.split = True
    draft.split_debtor_ids.append(7)
    assert draft.total_installments == 12
    assert draft.split is True
    assert draft.split_debtor_ids == [7]


def test_expense_draft_carries_card_reference_for_card_payments() -> None:
    """A card payment draft keeps the CardRef and credit modality."""
    draft = _minimal_draft()
    draft.payment_method_type = "card"
    draft.modality = "credit"
    draft.card = CardRef(
        id=5, nickname="Nubank", payment_method_id=3, due_day=10, closing_day=3
    )
    assert draft.card is not None
    assert draft.card.due_day == 10
    assert draft.modality == "credit"


# ---------------------------------------------------------------------------
# SaveResult (Req 6.3 outcome)
# ---------------------------------------------------------------------------


def test_save_result_success_carries_expense_id() -> None:
    """A successful save reports ok=True with the new expense id."""
    result = SaveResult(ok=True, expense_id=42)
    assert result.ok is True
    assert result.expense_id == 42
    assert result.errors == []


def test_save_result_failure_carries_errors() -> None:
    """A failed save reports ok=False with a list of readable errors."""
    result = SaveResult(ok=False, errors=["Nome vazio", "Valor inválido: 0"])
    assert result.ok is False
    assert result.expense_id is None
    assert result.errors == ["Nome vazio", "Valor inválido: 0"]


def test_save_result_defaults_are_independent_lists() -> None:
    """Each SaveResult gets its own errors list (no shared mutable default)."""
    first = SaveResult(ok=False)
    second = SaveResult(ok=False)
    first.errors.append("boom")
    assert second.errors == []


# ---------------------------------------------------------------------------
# installment-value-mode: new DTO fields (Req 1.4, 2.2, 5.2, 8.2)
# ---------------------------------------------------------------------------


def test_expense_draft_value_type_defaults_to_total_and_is_mutable() -> None:
    """value_type defaults to 'total' (legacy behavior) and can be switched."""
    draft = _minimal_draft()
    assert draft.value_type == "total"
    draft.value_type = "installment"
    assert draft.value_type == "installment"


def test_expense_draft_current_installment_defaults_to_one_and_is_mutable() -> None:
    """current_installment defaults to 1 (new purchase) and can be changed."""
    draft = _minimal_draft()
    assert draft.current_installment == 1
    draft.current_installment = 4
    assert draft.current_installment == 4


def test_installment_preview_line_is_existing_defaults_false_and_frozen() -> None:
    """is_existing defaults to False and the line stays immutable."""
    line = InstallmentPreviewLine(
        number=1, amount_centavos=10_000, due_date=date(2026, 10, 10)
    )
    assert line.is_existing is False
    with pytest.raises(FrozenInstanceError):
        line.is_existing = True  # type: ignore[misc]


def test_field_visibility_show_value_type_defaults_false() -> None:
    """show_value_type defaults to False so existing constructors stay valid."""
    visibility = FieldVisibility(show_modality=True, show_debtor=False)
    assert visibility.show_value_type is False
