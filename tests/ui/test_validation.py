"""Unit tests for ExpenseFormViewModel.validate — draft validation rules.

validate is a pure viewmodel method (no Qt, no DB): given an ExpenseDraft it
returns a list of readable pt-BR error strings, each carrying the offending
value. An empty list means the draft is valid. Multiple broken rules accumulate
into a single list so the view can show every problem at once.

Covers Requirement 10.2 (invalid value → validation error with the offending
value and expected shape, view blocks the save) and Requirement 6.3 (surface
errors; here, before persistence). Each rule from design.md "Error Handling"
has its own test: empty name, non-positive total, fewer than one installment,
ref_month outside 1-12, missing required date per payment method, and split
marked without debtors.
"""

from datetime import date

from hypothesis import given, settings
from hypothesis import strategies as st

from ui.dto import ExpenseDraft
from ui.viewmodels.expense_form import ExpenseFormViewModel

# ---------------------------------------------------------------------------
# Draft builder — a valid baseline each test perturbs on exactly one field.
# ---------------------------------------------------------------------------


def _valid_pix_draft(**overrides: object) -> ExpenseDraft:
    """A valid pix draft (purchase_date present, no split) with field overrides."""
    base = ExpenseDraft(
        name="Mercado",
        total_amount=5000,
        ref_month=10,
        ref_year=2026,
        person_id=1,
        category_id=1,
        payment_method_id=2,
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
    for key, value in overrides.items():
        setattr(base, key, value)
    return base


def _validate(**overrides: object) -> list[str]:
    return ExpenseFormViewModel().validate(_valid_pix_draft(**overrides))


# ---------------------------------------------------------------------------
# Happy path — a complete, consistent draft produces no errors.
# ---------------------------------------------------------------------------


def test_valid_draft_has_no_errors() -> None:
    """A consistent draft returns an empty error list."""
    assert _validate() == []


# ---------------------------------------------------------------------------
# Name — empty / whitespace-only (Requirement 10.2)
# ---------------------------------------------------------------------------


def test_empty_name_is_rejected() -> None:
    """An empty name produces a readable pt-BR error."""
    errors = _validate(name="")

    assert len(errors) == 1
    assert "Nome" in errors[0]


def test_whitespace_only_name_is_rejected() -> None:
    """A name of only whitespace counts as empty."""
    errors = _validate(name="   ")

    assert len(errors) == 1
    assert "Nome" in errors[0]


# ---------------------------------------------------------------------------
# total_amount <= 0 (Requirement 10.2)
# ---------------------------------------------------------------------------


def test_zero_total_amount_is_rejected_with_value() -> None:
    """total_amount == 0 is rejected and the message names the value."""
    errors = _validate(total_amount=0)

    assert len(errors) == 1
    assert "0" in errors[0]


def test_negative_total_amount_is_rejected_with_value() -> None:
    """A negative total is rejected and the message names the offending value."""
    errors = _validate(total_amount=-250)

    assert len(errors) == 1
    assert "-250" in errors[0]


# ---------------------------------------------------------------------------
# total_installments < 1 (Requirement 10.2)
# ---------------------------------------------------------------------------


def test_zero_installments_is_rejected_with_value() -> None:
    """Fewer than one installment is rejected and the value appears."""
    errors = _validate(total_installments=0)

    assert len(errors) == 1
    assert "0" in errors[0]


# ---------------------------------------------------------------------------
# ref_month outside 1-12 (Requirement 10.2)
# ---------------------------------------------------------------------------


def test_ref_month_above_range_is_rejected_with_value() -> None:
    """ref_month == 13 is outside 1-12 and the value appears in the message."""
    errors = _validate(ref_month=13)

    assert len(errors) == 1
    assert "13" in errors[0]


def test_ref_month_below_range_is_rejected_with_value() -> None:
    """ref_month == 0 is outside 1-12 and the value appears in the message."""
    errors = _validate(ref_month=0)

    assert len(errors) == 1
    assert "0" in errors[0]


# ---------------------------------------------------------------------------
# Required date missing per payment method (Requirement 10.2)
# ---------------------------------------------------------------------------


def test_boleto_without_user_due_date_is_rejected() -> None:
    """Boleto needs a user_due_date; missing one is rejected."""
    errors = ExpenseFormViewModel().validate(
        _valid_pix_draft(
            payment_method_type="boleto",
            purchase_date=None,
            user_due_date=None,
        )
    )

    assert len(errors) == 1
    assert "data" in errors[0].lower()


def test_boleto_with_user_due_date_is_accepted() -> None:
    """Boleto with a user_due_date passes (purchase_date is irrelevant)."""
    errors = ExpenseFormViewModel().validate(
        _valid_pix_draft(
            payment_method_type="boleto",
            purchase_date=None,
            user_due_date=date(2026, 10, 15),
        )
    )

    assert errors == []


def test_pix_without_any_date_is_rejected() -> None:
    """Pix with neither purchase_date nor user_due_date is rejected."""
    errors = _validate(purchase_date=None, user_due_date=None)

    assert len(errors) == 1
    assert "data" in errors[0].lower()


def test_pix_with_only_user_due_date_is_accepted() -> None:
    """Pix with just a user_due_date (no purchase_date) passes."""
    errors = _validate(purchase_date=None, user_due_date=date(2026, 10, 5))

    assert errors == []


# ---------------------------------------------------------------------------
# split marked without debtors (Requirement 10.2 / 6.3)
# ---------------------------------------------------------------------------


def test_split_without_debtors_is_rejected() -> None:
    """split=True with an empty split_debtor_ids list is rejected."""
    errors = _validate(split=True, split_debtor_ids=[])

    assert len(errors) == 1
    assert "divis" in errors[0].lower() or "devedor" in errors[0].lower()


def test_split_with_debtors_is_accepted() -> None:
    """split=True with at least one debtor passes."""
    errors = _validate(split=True, split_debtor_ids=[2])

    assert errors == []


# ---------------------------------------------------------------------------
# Accumulation — several broken rules return several messages (Requirement 10.2)
# ---------------------------------------------------------------------------


def test_multiple_failures_accumulate() -> None:
    """Every broken rule contributes one message; the list collects them all."""
    errors = ExpenseFormViewModel().validate(
        _valid_pix_draft(
            name="",
            total_amount=0,
            total_installments=0,
            ref_month=13,
        )
    )

    assert len(errors) == 4


# ---------------------------------------------------------------------------
# current_installment outside 1..total_installments (installment-value-mode,
# Requirements 4.1, 4.2)
# ---------------------------------------------------------------------------


def test_current_installment_above_total_is_rejected_with_both_values() -> None:
    """13 of 12 is rejected with the exact pt-BR message naming both values."""
    errors = _validate(total_installments=12, current_installment=13)

    assert errors == ["Parcela atual inválida: 13 de 12. Informe um valor entre 1 e 12."]


def test_current_installment_zero_is_rejected_with_both_values() -> None:
    """0 of 12 is rejected and the message names 0 and 12."""
    errors = _validate(total_installments=12, current_installment=0)

    assert len(errors) == 1
    assert "0" in errors[0] and "12" in errors[0]


def test_current_installment_inside_range_is_accepted() -> None:
    """1, 5 and 12 of 12 produce no current-installment error."""
    for current in (1, 5, 12):
        assert _validate(total_installments=12, current_installment=current) == []


def test_current_installment_rule_does_not_duplicate_invalid_installments() -> None:
    """With total_installments < 1 only the installments rule reports."""
    errors = _validate(total_installments=0, current_installment=1)

    assert len(errors) == 1
    assert "Parcelas inválidas" in errors[0]


# Feature: installment-value-mode, Property 7: Current installment validation
# names both values.
# **Validates: Requirements 4.1, 4.2**
@settings(max_examples=100)
@given(
    total=st.integers(min_value=1, max_value=60),
    current=st.integers(min_value=-5, max_value=120),
)
def test_property_current_installment_error_iff_out_of_range(
    total: int, current: int
) -> None:
    """An error mentioning both values appears iff current is outside 1..total."""
    errors = _validate(total_installments=total, current_installment=current)
    current_errors = [e for e in errors if "Parcela atual" in e]

    if 1 <= current <= total:
        assert current_errors == []
        return
    assert len(current_errors) == 1
    assert str(current) in current_errors[0]
    assert str(total) in current_errors[0]
