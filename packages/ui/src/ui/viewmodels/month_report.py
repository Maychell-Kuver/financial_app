"""MonthReportViewModel — the Relatórios donut: categories plus unused budget.

Besides the spending per category (every bill of the competence month), the
report adds up to two blue slices: the part of the family salary and the part of
the Vale not used yet. Spending paid with a Vale is deducted only from the Vale;
everything else only from the salary. Bills with a debtor are deducted only when
``include_debtors`` is True; the category slices always show them. Debtor
parts count only their open (unpaid) amount, both in the slices and in that
deduction (see ``period_entries``).

When spending exceeds a budget its slice is dropped and a warning is returned.
A budget that is 0 (no salary registered, no Vale recharge in force) produces
neither a slice nor a warning. Qt-free; persistence only through repositories.
"""

from dataclasses import dataclass
from enum import Enum

from sqlalchemy.orm import Session

from ui.dto import CategorySlice, PaymentMethodRef
from ui.formatting import centavos_to_reais_str
from ui.viewmodels.category_spending import (
    SpendEntry,
    category_label,
    color_index_for,
    format_tenths_of_percent,
    period_entries,
    split_tenths_of_percent,
    totals_by_category,
)
from ui.viewmodels.household_budget import (
    salary_total_cents,
    voucher_payment_method_ids,
    voucher_total_cents,
)
from ui.viewmodels.payment_method_spending import (
    payment_color_index,
    payment_group_label,
    totals_by_payment_method,
)
from ui.viewmodels.unused_amounts import unused_amount
from ui.widgets.chart_palette import SALARY_UNUSED_COLOR, VOUCHER_UNUSED_COLOR

SALARY_UNUSED_LABEL = "Parte do Salário não usada"
VOUCHER_UNUSED_LABEL = "Parte do vale não usada"

# (slice label, color, word used in the overspend warning)
_SALARY_STYLE = (SALARY_UNUSED_LABEL, SALARY_UNUSED_COLOR, "salário")
_VOUCHER_STYLE = (VOUCHER_UNUSED_LABEL, VOUCHER_UNUSED_COLOR, "vale")


class ReportGrouping(Enum):
    """What the spending slices are grouped by (the blue slices stay either way)."""

    CATEGORY = "category"
    PAYMENT_METHOD = "payment_method"


@dataclass(frozen=True)
class MonthReport:
    """Slices for the donut (categories first, then the blues) and warnings."""

    slices: list[CategorySlice]
    warnings: list[str]


@dataclass(frozen=True)
class _Item:
    """A slice before its percentage is known."""

    label: str
    amount: int
    color_index: int
    color_hex: str | None = None


def split_spending(
    entries: list[SpendEntry], voucher_method_ids: frozenset[int], include_debtors: bool
) -> tuple[int, int]:
    """Return (spent on salary, spent on Vale) for the entries that count.

    Example:
        >>> split_spending(entries, frozenset({4}), include_debtors=False)
        (10000, 0)
    """
    salary = voucher = 0
    for entry in entries:
        if entry.expense.debtor_id is not None and not include_debtors:
            continue
        if entry.expense.payment_method_id in voucher_method_ids:
            voucher += entry.amount
        else:
            salary += entry.amount
    return salary, voucher


class MonthReportViewModel:
    """Build the month's ``MonthReport`` for the donut chart.

    ``category_names`` maps every category id to its name (also the stable
    color order). ``payment_methods`` is only needed for the PAYMENT_METHOD
    grouping. Example:
        >>> MonthReportViewModel(session, {1: "Mercado"}).report_for_period(2026, 11, False)
        MonthReport(slices=[...], warnings=[])
    """

    def __init__(
        self,
        session: Session,
        category_names: dict[int, str],
        payment_methods: list[PaymentMethodRef] | None = None,
    ) -> None:
        self._session = session
        self._category_names = category_names
        self._payment_methods = payment_methods or []

    def report_for_period(
        self,
        year: int,
        month: int,
        include_debtors: bool,
        grouping: ReportGrouping = ReportGrouping.CATEGORY,
    ) -> MonthReport:
        """Return the slices and overspend warnings for the competence month."""
        entries = period_entries(self._session, year, month)
        spent_salary, spent_voucher = split_spending(
            entries, voucher_payment_method_ids(self._session), include_debtors
        )
        budgets = (
            (_SALARY_STYLE, salary_total_cents(self._session, year, month), spent_salary),
            (_VOUCHER_STYLE, voucher_total_cents(self._session, year, month), spent_voucher),
        )
        items = self._spending_items(entries, grouping)
        warnings: list[str] = []
        for style, total, spent in budgets:
            self._add_unused(items, warnings, style, total, spent)
        return MonthReport(slices=self._to_slices(items), warnings=warnings)

    def _spending_items(
        self, entries: list[SpendEntry], grouping: ReportGrouping
    ) -> list[_Item]:
        """Spending slices grouped as requested, largest first."""
        if grouping is ReportGrouping.PAYMENT_METHOD:
            return self._payment_method_items(entries)
        return self._category_items(entries)

    def _payment_method_items(self, entries: list[SpendEntry]) -> list[_Item]:
        """Payment-method totals (card credit/debit apart), largest first."""
        methods = self._payment_methods
        totals = totals_by_payment_method(entries, methods)
        ranked = sorted(totals.items(), key=lambda pair: -pair[1])
        return [
            _Item(
                payment_group_label(group, methods),
                amount,
                payment_color_index(group, methods),
            )
            for group, amount in ranked
        ]

    def _category_items(self, entries: list[SpendEntry]) -> list[_Item]:
        """Category totals, largest first."""
        totals = totals_by_category(entries)
        ranked = sorted(totals.items(), key=lambda pair: -pair[1])
        return [
            _Item(
                category_label(self._category_names, category_id),
                amount,
                color_index_for(self._category_names, category_id),
            )
            for category_id, amount in ranked
        ]

    @staticmethod
    def _add_unused(
        items: list[_Item],
        warnings: list[str],
        style: tuple[str, str, str],
        total: int,
        spent: int,
    ) -> None:
        """Append the unused slice, or an overspend warning, for one budget."""
        label, color, kind = style
        if total <= 0:
            return
        result = unused_amount(total, spent)
        if result.remaining > 0:
            items.append(_Item(label, result.remaining, 0, color))
        if result.excess > 0:
            excess = centavos_to_reais_str(result.excess)
            warnings.append(f"Gastos acima do {kind} em {excess}")

    @staticmethod
    def _to_slices(items: list[_Item]) -> list[CategorySlice]:
        """Attach display amounts and percentages (summing to 100,0%)."""
        shares = split_tenths_of_percent([item.amount for item in items])
        return [
            CategorySlice(
                category_label=item.label,
                amount_cents=item.amount,
                amount_display=centavos_to_reais_str(item.amount),
                percent_display=format_tenths_of_percent(share),
                color_index=item.color_index,
                color_hex=item.color_hex,
            )
            for item, share in zip(items, shares)
        ]
