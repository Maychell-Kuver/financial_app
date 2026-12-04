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

from dataclasses import replace
from datetime import date

from hypothesis import given, settings
from hypothesis import strategies as st

from ui.dto import CardRef, ExpenseDraft, InstallmentPreview
from ui.viewmodels.expense_form import ExpenseFormViewModel, split_centavos

# ---------------------------------------------------------------------------
# Draft builders — keep each test focused on the fields that matter to it.
# ---------------------------------------------------------------------------


def _card_ref(due_day: int = 10) -> CardRef:
    # closing_day == due_day: with no purchase_date the competence is ref_month,
    # the invoice closes the next month and the first due date is one month
    # after that (competence fix: closing day is now real).
    return CardRef(id=1, nickname="Nubank", payment_method_id=7, due_day=due_day, closing_day=due_day)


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
    """set/2026, 12x, closing=due=10, no purchase date → 1ª em 10/11/2026, 12ª em 10/10/2027."""
    preview = ExpenseFormViewModel().build_preview(_credit_draft(), _card_ref())

    assert preview.valid is True
    assert len(preview.lines) == 12
    assert preview.lines[0].due_date == date(2026, 11, 10)
    assert preview.lines[11].due_date == date(2027, 10, 10)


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

    assert preview.summary == "12x de R$ 100,00 — 1ª em 10/11/2026"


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


# ---------------------------------------------------------------------------
# installment-value-mode: full plan + is_existing (Requirements 5.1, 5.3, 5.4)
# ---------------------------------------------------------------------------

def test_full_plan_has_all_lines_when_starting_mid_plan() -> None:
    """current_installment=5 of 12 still previews lines 1..12 (5.1)."""
    draft = replace(_credit_draft(), current_installment=5)

    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    assert preview.valid is True
    assert [line.number for line in preview.lines] == list(range(1, 13))


def test_first_installment_marks_no_line_as_existing() -> None:
    """current_installment=1 → every line is_existing=False (5.4)."""
    preview = ExpenseFormViewModel().build_preview(_credit_draft(), _card_ref())

    assert all(line.is_existing is False for line in preview.lines)


def test_mid_plan_marks_previous_lines_as_existing() -> None:
    """current_installment=5 → lines 1..4 existing, 5..12 new (5.3)."""
    draft = replace(_credit_draft(), current_installment=5)

    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    flags = [line.is_existing for line in preview.lines]
    assert flags == [True] * 4 + [False] * 8


@st.composite
def _plan_draft(draw: st.DrawFn) -> ExpenseDraft:
    """A valid credit draft with 1 <= current_installment <= total_installments."""
    total_installments = draw(st.integers(min_value=1, max_value=48))
    draft = _credit_draft(
        total_amount=draw(st.integers(min_value=1, max_value=10_000_000)),
        total_installments=total_installments,
        ref_month=draw(st.integers(min_value=1, max_value=12)),
        ref_year=draw(st.integers(min_value=2000, max_value=2100)),
    )
    current = draw(st.integers(min_value=1, max_value=total_installments))
    value_type = draw(st.sampled_from(["installment", "total"]))
    return replace(draft, current_installment=current, value_type=value_type)


# Feature: installment-value-mode, Property 4: Plano completo gera uma linha por
# parcela, numeradas 1..M
@settings(max_examples=100)
@given(draft=_plan_draft())
def test_property_full_plan_one_line_per_installment(draft: ExpenseDraft) -> None:
    """**Validates: Requirements 5.1**"""
    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    assert preview.valid is True
    numbers = [line.number for line in preview.lines]
    assert numbers == list(range(1, draft.total_installments + 1))


# Feature: installment-value-mode, Property 5: Flags is_existing seguem
# current_installment
@settings(max_examples=100)
@given(draft=_plan_draft())
def test_property_is_existing_follows_current_installment(
    draft: ExpenseDraft,
) -> None:
    """**Validates: Requirements 5.3, 5.4**"""
    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    for line in preview.lines:
        assert line.is_existing == (line.number < draft.current_installment)
    if draft.current_installment == 1:
        assert not any(line.is_existing for line in preview.lines)


@st.composite
def _non_credit_plan_draft(draw: st.DrawFn) -> ExpenseDraft:
    """A valid pix draft (purchase date set) with 1 <= current <= total."""
    total_installments = draw(st.integers(min_value=1, max_value=48))
    purchase = draw(st.dates(min_value=date(2000, 1, 1), max_value=date(2100, 12, 31)))
    current = draw(st.integers(min_value=1, max_value=total_installments))
    draft = replace(_pix_draft(purchase, None), total_installments=total_installments)
    return replace(draft, current_installment=current)


def _months_after(start: date, months: int) -> date:
    """Independent oracle: advance months, clamping the day to 28 like the service.

    Offset 0 is the first due date itself and keeps its real day.
    """
    if months == 0:
        return start
    index = start.year * 12 + (start.month - 1) + months
    return date(index // 12, index % 12 + 1, min(start.day, 28))


# Feature: installment-value-mode, Property 6: Vencimentos coincidem com o
# cálculo do plano completo
@settings(max_examples=100)
@given(draft=_plan_draft())
def test_property_credit_due_dates_match_full_plan(draft: ExpenseDraft) -> None:
    """**Validates: Requirements 3.1, 3.2**"""
    from core.services.due_date import calculate_credit_schedule

    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    # Contract change (competence fix): without purchase_date the credit plan
    # follows the new fallback in calculate_credit_schedule, not the legacy
    # calculate_due_dates.
    card = _card_ref()
    expected = [
        s.due_date
        for s in calculate_credit_schedule(
            None,
            draft.ref_month,
            draft.ref_year,
            draft.total_installments,
            card.closing_day,
            card.due_day,
            # Contract change: the reference data belongs to the current installment.
            start_installment=draft.current_installment,
        )
    ]
    assert [line.due_date for line in preview.lines] == expected


# Feature: installment-value-mode, Property 6: Vencimentos coincidem com o
# cálculo do plano completo
@settings(max_examples=100)
@given(draft=_non_credit_plan_draft())
def test_property_non_credit_due_dates_are_first_plus_offset(
    draft: ExpenseDraft,
) -> None:
    """**Validates: Requirements 3.3**"""
    preview = ExpenseFormViewModel().build_preview(draft, None)

    # Contract change: the provided date belongs to the CURRENT installment;
    # earlier ones step back and later ones forward.
    anchor = preview.lines[draft.current_installment - 1].due_date
    assert anchor == draft.purchase_date
    for line in preview.lines:
        assert line.due_date == _months_after(anchor, line.number - draft.current_installment)


@st.composite
def _installment_mode_draft(draw: st.DrawFn) -> tuple[ExpenseDraft, int]:
    """A draft as draft_from_dialog builds it in installment mode: total = V x M."""
    base = draw(_plan_draft())
    per_installment = draw(st.integers(min_value=1, max_value=1_000_000))
    total = per_installment * base.total_installments
    return replace(base, value_type="installment", total_amount=total), per_installment


# Feature: installment-value-mode, Property 2: Valores das parcelas refletem o
# tipo de valor
@settings(max_examples=100)
@given(case=_installment_mode_draft())
def test_property_installment_mode_amounts_are_all_equal(
    case: tuple[ExpenseDraft, int],
) -> None:
    """**Validates: Requirements 1.6, 7.4**"""
    draft, per_installment = case

    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    assert preview.valid is True
    assert [line.amount_centavos for line in preview.lines] == [
        per_installment
    ] * draft.total_installments


# Feature: installment-value-mode, Property 2: Valores das parcelas refletem o
# tipo de valor
@settings(max_examples=100)
@given(draft=_plan_draft())
def test_property_total_mode_amounts_put_remainder_on_first(
    draft: ExpenseDraft,
) -> None:
    """**Validates: Requirements 7.5**"""
    draft = replace(draft, value_type="total")

    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    amounts = [line.amount_centavos for line in preview.lines]
    assert amounts == split_centavos(draft.total_amount, draft.total_installments)
    assert sum(amounts) == draft.total_amount


# ---------------------------------------------------------------------------
# Summary variants and out-of-range current_installment (Task 3.4)
# ---------------------------------------------------------------------------


def test_summary_installment_mode_includes_total() -> None:
    """value_type=installment, N=1 → '(Total: R$ 1.200,00)' before '1ª em' (6.4)."""
    draft = replace(_credit_draft(), value_type="installment")

    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    assert preview.summary == (
        "12x de R$ 100,00 (Total: R$ 1.200,00) — 1ª em 10/11/2026"
    )


def test_summary_mid_plan_uses_a_partir_da() -> None:
    """value_type=total, N=5 → '— a partir da 5ª em {data da parcela 5}' (6.6).

    Contract change: installment 5 now lands on 10/11/2026, where installment 1
    used to land (the reference data belongs to the current installment).
    """
    draft = replace(_credit_draft(), current_installment=5)

    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    assert preview.summary == "12x de R$ 100,00 — a partir da 5ª em 10/11/2026"


def test_current_installment_out_of_range_names_both_values() -> None:
    """current_installment 13 of 12 → invalid preview naming 13 and 12 (5.5)."""
    draft = replace(_credit_draft(), current_installment=13)

    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    assert preview.valid is False
    assert preview.lines == ()
    assert "13" in preview.summary and "12" in preview.summary


@st.composite
def _out_of_range_draft(draw: st.DrawFn) -> ExpenseDraft:
    """A draft whose current_installment lies outside [1, total_installments]."""
    draft = draw(_plan_draft())
    below = draw(st.integers(min_value=-5, max_value=0))
    above = draw(
        st.integers(
            min_value=draft.total_installments + 1,
            max_value=draft.total_installments + 50,
        )
    )
    return replace(draft, current_installment=draw(st.sampled_from([below, above])))


# Feature: installment-value-mode, Property 8: Preview inválido para
# current_installment fora da faixa
@settings(max_examples=100)
@given(draft=_out_of_range_draft())
def test_property_out_of_range_current_installment_is_invalid(
    draft: ExpenseDraft,
) -> None:
    """**Validates: Requirements 5.5**"""
    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    assert preview.valid is False
    assert preview.lines == ()
    assert preview.summary != ""
    assert str(draft.current_installment) in preview.summary
    assert str(draft.total_installments) in preview.summary


# Feature: installment-value-mode, Property 11: Resumo reflete value_type
@settings(max_examples=100)
@given(draft=_plan_draft())
def test_property_summary_reflects_value_type(draft: ExpenseDraft) -> None:
    """**Validates: Requirements 6.4, 6.5**"""
    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    assert ("(Total:" in preview.summary) == (draft.value_type == "installment")


# Feature: installment-value-mode, Property 12: Resumo reflete
# current_installment
@settings(max_examples=100)
@given(draft=_plan_draft())
def test_property_summary_reflects_current_installment(
    draft: ExpenseDraft,
) -> None:
    """**Validates: Requirements 6.6, 6.7**"""
    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    assert ("a partir da" in preview.summary) == (draft.current_installment > 1)
    # The leading "— " avoids matching "41ª em" / "11ª em" as a "1ª em" substring.
    assert ("— 1ª em" in preview.summary) == (draft.current_installment == 1)


# Feature: installment-value-mode, Property 13: Caminho default permanece
# inalterado (não-regressão)
@settings(max_examples=100)
@given(draft=_plan_draft())
def test_property_default_path_summary_is_unchanged(draft: ExpenseDraft) -> None:
    """**Validates: Requirements 8.4**"""
    from ui.formatting import centavos_to_reais_str, date_to_br

    draft = replace(draft, value_type="total", current_installment=1)

    preview = ExpenseFormViewModel().build_preview(draft, _card_ref())

    first = preview.lines[0]
    assert preview.summary == (
        f"{draft.total_installments}x de "
        f"{centavos_to_reais_str(first.amount_centavos)}"
        f" — 1ª em {date_to_br(first.due_date)}"
    )
    assert not any(line.is_existing for line in preview.lines)


# Regression (card-management Req 8.4 / 10.6): a debit card draft must follow the
# non-credit path (purchase date), never the card's due_day.
def test_debit_card_draft_ignores_card_due_day() -> None:
    draft = replace(
        _credit_draft(total_installments=1),
        modality="debit",
        purchase_date=date(2026, 9, 5),
    )

    preview = ExpenseFormViewModel().build_preview(draft, _card_ref(due_day=10))

    assert preview.valid
    assert preview.lines[0].due_date == date(2026, 9, 5)
