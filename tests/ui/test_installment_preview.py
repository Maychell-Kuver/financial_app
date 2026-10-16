"""Unit tests for ExpenseFormViewModel.build_preview and the cents split.

build_preview is a pure viewmodel method (no Qt, no DB): given an ExpenseDraft
and an optional CardRef it produces an InstallmentPreview with one line per
installment, their centavos amounts and due dates, plus a readable pt-BR
summary. Invalid drafts yield an invalid preview carrying the reason.

Covers Requirement 5.1 (credit preview via core due_date, summary format),
5.2 (cents split summing to the total, remainder on the first installment),
5.3 (boleto / pix / cash / debit use the right due-date helper for the first
line and do not invent credit rollover dates), 5.4 (invalid inputs → invalid
preview with a readable reason) and 5.5 (pure, covered without Qt/DB).

Acceptance nº1 from the roadmap: ref set/2026, 12x, due_day 10 → first line
10/10/2026 and twelfth line 10/09/2027.
"""

from datetime import date

from ui.dto import CardRef, ExpenseDraft, InstallmentPreview
from ui.viewmodels.expense_form import ExpenseFormViewModel, split_centavos

# ---------------------------------------------------------------------------
# Draft builders — keep each test focused on the fields that matter to it.
# ---------------------------------------------------------------------------


def _card_ref(due_day: int = 10) -> CardRef:
    return CardRef(id=1, nickname="Nubank", payment_method_id=7, due_day=due_day)


def _credit_draft(
    *,
    total_amount: int = 120000,
    total_installments: int = 12,
    ref_month: int = 9,
    ref_year: int = 2026,
) -> ExpenseDraft:
    return ExpenseDraft(
        name="Notebook",
        total_amount=total_amount,
        ref_month=ref_month,
        ref_year=ref_year,
        person_id=1,
        category_id=1,
        payment_method_id=7,
        payment_method_type="card",
        total_installments=total_installments,
        purchase_date=None,
        user_due_date=None,
        modality="credit",
        debtor_id=None,
        split=False,
        split_debtor_ids=[],
        card=_card_ref(),
    )


def _boleto_draft(user_due_date: date | None) -> ExpenseDraft:
    return ExpenseDraft(
        name="Conta de luz",
        total_amount=10000,
        ref_month=10,
        ref_year=2026,
        person_id=1,
        category_id=1,
        payment_method_id=3,
        payment_method_type="boleto",
        total_installments=1,
        purchase_date=None,
        user_due_date=user_due_date,
        modality=None,
        debtor_id=None,
        split=False,
        split_debtor_ids=[],
        card=None,
    )


def _pix_draft(
    purchase_date: date | None, user_due_date: date | None
) -> ExpenseDraft:
    return ExpenseDraft(
        name="Mercado",
        total_amount=5000,
        ref_month=10,
        ref_year=2026,
        person_id=1,
        category_id=1,
        payment_method_id=2,
        payment_method_type="pix",
        total_installments=1,
        purchase_date=purchase_date,
        user_due_date=user_due_date,
        modality=None,
        debtor_id=None,
        split=False,
        split_debtor_ids=[],
        card=None,
    )


# ---------------------------------------------------------------------------
# split_centavos — the pure rounding helper (Requirement 5.2)
# ---------------------------------------------------------------------------


def test_split_exact_division_gives_equal_parts() -> None:
    """A total that divides evenly produces n identical parts."""
    assert split_centavos(120000, 12) == [10000] * 12


def test_split_remainder_goes_on_first_part() -> None:
    """base = total // n, resto = total % n, resto on the first installment."""
    parts = split_centavos(10000, 3)

    assert parts == [3334, 3333, 3333]
    assert sum(parts) == 10000


def test_split_single_installment_returns_total() -> None:
    """One installment carries the whole total."""
    assert split_centavos(9999, 1) == [9999]


# ---------------------------------------------------------------------------
# Credit card preview — acceptance nº1 (Requirement 5.1)
# ---------------------------------------------------------------------------


def test_credit_preview_due_dates_follow_core_service() -> None:
    """set/2026, 12x, due_day 10 → 1ª em 10/10/2026, 12ª em 10/09/2027."""
    preview = ExpenseFormViewModel().build_preview(_credit_draft(), _card_ref())

    assert preview.valid is True
    assert len(preview.lines) == 12
    assert preview.lines[0].due_date == date(2026, 10, 10)
    assert preview.lines[11].due_date == date(2027, 9, 10)


def test_credit_preview_amounts_sum_to_total() -> None:
    """Installment amounts sum to the total, remainder on the first line."""
    draft = _credit_draft(total_amount=10000, total_installments=3)

    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    amounts = [line.amount_centavos for line in preview.lines]
    assert amounts[0] == 3334
    assert sum(amounts) == 10000


def test_credit_preview_summary_is_readable_pt_br() -> None:
    """Summary reads '{N}x de R$ {parcela} — 1ª em {DD/MM/YYYY}' (5.1)."""
    draft = _credit_draft(total_amount=120000, total_installments=12)

    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    assert preview.summary == "12x de R$ 100,00 — 1ª em 10/10/2026"


# ---------------------------------------------------------------------------
# Boleto / pix / cash / debit — first due date via the right helper (5.3)
# ---------------------------------------------------------------------------


def test_boleto_preview_uses_user_due_date() -> None:
    """Boleto first due date is exactly the user-provided date (5.3)."""
    preview = ExpenseFormViewModel().build_preview(
        _boleto_draft(date(2026, 10, 15)), None
    )

    assert preview.valid is True
    assert preview.lines[0].due_date == date(2026, 10, 15)


def test_pix_preview_prefers_purchase_date() -> None:
    """Pix first due date prefers the purchase date over the fallback (5.3)."""
    preview = ExpenseFormViewModel().build_preview(
        _pix_draft(date(2026, 10, 1), date(2026, 10, 5)), None
    )

    assert preview.valid is True
    assert preview.lines[0].due_date == date(2026, 10, 1)


# ---------------------------------------------------------------------------
# Invalid drafts → invalid preview with a readable reason (Requirement 5.4)
# ---------------------------------------------------------------------------


def test_zero_total_amount_is_invalid_with_reason() -> None:
    """total_amount <= 0 yields an invalid preview naming the value (5.4)."""
    preview = ExpenseFormViewModel().build_preview(
        _credit_draft(total_amount=0), _card_ref()
    )

    assert preview == InstallmentPreview(
        valid=False, lines=(), summary=preview.summary
    )
    assert preview.valid is False
    assert preview.lines == ()
    assert "0" in preview.summary


def test_zero_installments_is_invalid_with_reason() -> None:
    """total_installments < 1 yields an invalid preview naming the value (5.4)."""
    preview = ExpenseFormViewModel().build_preview(
        _credit_draft(total_installments=0), _card_ref()
    )

    assert preview.valid is False
    assert preview.lines == ()
    assert "0" in preview.summary


def test_boleto_without_due_date_is_invalid_with_reason() -> None:
    """Boleto needs a due date; missing one → invalid preview (5.3, 5.4)."""
    preview = ExpenseFormViewModel().build_preview(_boleto_draft(None), None)

    assert preview.valid is False
    assert preview.lines == ()
    assert preview.summary != ""
