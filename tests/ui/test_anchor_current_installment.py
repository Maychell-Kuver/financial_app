"""The due date belongs to the CURRENT installment, not to installment 1.

Covers the preview of a purchase registered mid-plan (e.g. a 48x pix loan at the
4th): installments before the current one step back month by month and are
flagged ``is_existing``; the following ones step forward.
"""

from dataclasses import replace
from datetime import date

from tests.ui.test_installment_preview import _boleto_draft, _card_ref, _credit_draft
from tests.ui.test_installment_preview import _pix_draft
from ui.dto import ExpenseDraft
from ui.viewmodels.expense_form import ExpenseFormViewModel


def _loan_draft() -> ExpenseDraft:
    """48x pix loan, at the 4th installment, due date typed for that installment."""
    return replace(
        _pix_draft(None, date(2026, 12, 8)),
        total_amount=440_00 * 48,
        total_installments=48,
        current_installment=4,
        value_type="installment",
    )


def test_pix_current_installment_takes_the_typed_due_date() -> None:
    preview = ExpenseFormViewModel().build_preview(_loan_draft(), None)

    assert preview.valid is True
    assert preview.lines[3].due_date == date(2026, 12, 8)


def test_pix_previous_installments_step_back_and_next_step_forward() -> None:
    preview = ExpenseFormViewModel().build_preview(_loan_draft(), None)

    assert preview.lines[0].due_date == date(2026, 9, 8)
    assert preview.lines[2].due_date == date(2026, 11, 8)
    assert preview.lines[4].due_date == date(2027, 1, 8)
    assert preview.lines[47].due_date == date(2030, 8, 8)


def test_pix_flags_only_the_previous_installments_as_existing() -> None:
    preview = ExpenseFormViewModel().build_preview(_loan_draft(), None)

    flags = [line.is_existing for line in preview.lines]
    assert flags == [True] * 3 + [False] * 45


def test_pix_previous_installments_cross_the_year_backwards() -> None:
    draft = replace(_loan_draft(), user_due_date=date(2027, 1, 10), current_installment=2)

    preview = ExpenseFormViewModel().build_preview(draft, None)

    assert preview.lines[0].due_date == date(2026, 12, 10)
    assert preview.lines[1].due_date == date(2027, 1, 10)


def test_boleto_current_installment_takes_the_typed_due_date() -> None:
    draft = replace(
        _boleto_draft(date(2026, 11, 15)), total_installments=6, current_installment=3
    )

    preview = ExpenseFormViewModel().build_preview(draft, None)

    assert [line.due_date for line in preview.lines] == [
        date(2026, 9, 15),
        date(2026, 10, 15),
        date(2026, 11, 15),
        date(2026, 12, 15),
        date(2027, 1, 15),
        date(2027, 2, 15),
    ]


def test_credit_current_installment_lands_where_installment_one_lands_today() -> None:
    first = ExpenseFormViewModel().build_preview(_credit_draft(), _card_ref())
    mid = ExpenseFormViewModel().build_preview(
        replace(_credit_draft(), current_installment=4), _card_ref()
    )

    assert mid.lines[3].due_date == first.lines[0].due_date
    assert mid.lines[3].reference_month == first.lines[0].reference_month
    assert mid.lines[3].reference_year == first.lines[0].reference_year
    assert mid.lines[0].due_date < first.lines[0].due_date


def test_summary_names_the_typed_due_date_for_the_current_installment() -> None:
    preview = ExpenseFormViewModel().build_preview(_loan_draft(), None)

    assert preview.summary.endswith("a partir da 4ª em 08/12/2026")
