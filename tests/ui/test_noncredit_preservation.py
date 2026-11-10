"""Preservation tests for non-credit previews and listing derivations.

Property 2: Preservation. Pix, boleto, cash and card-debit previews, status
classification and the due-date column keep deriving from ``due_date``. These
pin the behavior observed on UNFIXED code and must PASS before and after the
fix. Assertions on persisted competence (reference_month/year) live in the
db/form tests of task 4, because those fields do not exist yet.

Validates: Requirements 3.1, 3.4, 3.5, 3.7
"""

from datetime import date

from hypothesis import given
from hypothesis import strategies as st

from ui.dto import CardRef, ExpenseDraft
from ui.viewmodels.expense_form import ExpenseFormViewModel
from ui.viewmodels.expense_list import classify_installment_status

_dates = st.dates(min_value=date(2000, 1, 1), max_value=date(2100, 12, 28))


def _draft(
    payment_method_type: str,
    *,
    total_installments: int = 1,
    purchase_date: date | None = None,
    user_due_date: date | None = None,
    modality: str | None = None,
    card: CardRef | None = None,
) -> ExpenseDraft:
    return ExpenseDraft(
        name="Gasto",
        total_amount=10000,
        ref_month=10,
        ref_year=2026,
        person_id=1,
        category_id=1,
        payment_method_id=3,
        payment_method_type=payment_method_type,
        total_installments=total_installments,
        purchase_date=purchase_date,
        user_due_date=user_due_date,
        modality=modality,  # type: ignore[arg-type]
        debtor_id=None,
        split=False,
        split_debtor_ids=[],
        card=card,
    )


def _due_dates(draft: ExpenseDraft, card: CardRef | None = None) -> list[date]:
    preview = ExpenseFormViewModel().build_preview(draft, card)
    assert preview.valid, preview.summary
    return [line.due_date for line in preview.lines]


def _step(start: date, count: int) -> list[date]:
    """Observed rule: monthly steps from ``start``, day capped at 28 after line 1."""
    out = [start]
    for i in range(1, count):
        idx = (start.month - 1) + i
        out.append(date(start.year + idx // 12, idx % 12 + 1, min(start.day, 28)))
    return out


# ---------------------------------------------------------------------------
# Previews
# ---------------------------------------------------------------------------


@given(due=_dates, n=st.integers(1, 24))
def test_boleto_preview_uses_user_date_and_steps_monthly(due: date, n: int) -> None:
    draft = _draft("boleto", total_installments=n, user_due_date=due)
    assert _due_dates(draft) == _step(due, n)


@given(purchase=_dates, user=_dates, n=st.integers(1, 24))
def test_pix_and_cash_preview_prefer_purchase_date(
    purchase: date, user: date, n: int
) -> None:
    for kind in ("pix", "cash"):
        draft = _draft(
            kind, total_installments=n, purchase_date=purchase, user_due_date=user
        )
        assert _due_dates(draft) == _step(purchase, n)


@given(user=_dates)
def test_pix_preview_falls_back_to_user_date(user: date) -> None:
    draft = _draft("pix", user_due_date=user)
    assert _due_dates(draft) == [user]


@given(purchase=_dates, n=st.integers(1, 12), due_day=st.integers(1, 31))
def test_card_debit_preview_ignores_credit_rules(
    purchase: date, n: int, due_day: int
) -> None:
    card = CardRef(id=1, nickname="Nu", payment_method_id=3, due_day=due_day, closing_day=1)
    draft = _draft(
        "card",
        total_installments=n,
        purchase_date=purchase,
        modality="debit",
        card=card,
    )
    assert _due_dates(draft, card) == _step(purchase, n)


def test_noncredit_preview_clamps_following_days_to_28() -> None:
    draft = _draft("boleto", total_installments=3, user_due_date=date(2026, 1, 31))
    assert _due_dates(draft) == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 28),
    ]


def test_noncredit_preview_rolls_over_year() -> None:
    draft = _draft("pix", total_installments=3, purchase_date=date(2026, 11, 15))
    assert _due_dates(draft) == [
        date(2026, 11, 15),
        date(2026, 12, 15),
        date(2027, 1, 15),
    ]


def test_noncredit_preview_missing_date_is_invalid_with_reason() -> None:
    preview = ExpenseFormViewModel().build_preview(_draft("pix"), None)
    assert not preview.valid
    assert "at least one must be provided" in preview.summary


# ---------------------------------------------------------------------------
# Status and due-date column derive from due_date
# ---------------------------------------------------------------------------


def test_status_pago_when_paid_meets_amount() -> None:
    assert (
        classify_installment_status(10_000, 10_000, date(2026, 10, 10), date(2026, 12, 1))
        == "Pago"
    )


def test_status_pendente_before_or_on_due_date() -> None:
    due = date(2026, 10, 10)
    assert classify_installment_status(10_000, 0, due, date(2026, 10, 10)) == "Pendente"
    assert classify_installment_status(10_000, 5_000, due, date(2026, 10, 1)) == "Pendente"


def test_status_vencido_after_due_date() -> None:
    assert (
        classify_installment_status(10_000, 0, date(2026, 10, 10), date(2026, 10, 11))
        == "Vencido"
    )


@given(due=_dates, today=_dates, paid=st.integers(0, 20_000))
def test_status_derives_only_from_due_date_and_paid(
    due: date, today: date, paid: int
) -> None:
    expected = "Pago" if paid >= 10_000 else ("Vencido" if due < today else "Pendente")
    assert classify_installment_status(10_000, paid, due, today) == expected


def test_due_date_column_is_due_date_in_br_format() -> None:
    from core.domain import Expense, Installment
    from ui.viewmodels.expense_list import map_installment_to_row

    expense = Expense(
        name="Mercado",
        total_amount=10_000,
        ref_month=10,
        ref_year=2026,
        person_id=1,
        category_id=1,
        payment_method_id=3,
        total_installments=1,
    )
    inst = Installment(expense_id=1, number=1, amount=10_000, due_date=date(2026, 12, 11))
    row = map_installment_to_row(inst, expense, "Pix", "Mercado", 0, date(2026, 12, 1))
    assert row.due_date_display == "11/12/2026"
    assert row.status == "Pendente"
