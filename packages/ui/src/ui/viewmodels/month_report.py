"""MonthReportViewModel — the Relatórios donut: categories plus unused budget.

Besides the spending per category (every bill of the competence month), the
report adds blue slices: the part of the family salary not used yet, then one
slice per Vale with the part of that Vale's recharge not used yet (all Vale
slices share one blue; the label names the Vale). Spending paid with a Vale is
deducted only from that Vale; everything else only from the salary. Bills with a debtor are deducted only when
``include_debtors`` is True; the category slices always show them. Debtor
parts count only their open (unpaid) amount, both in the slices and in that
deduction (see ``period_entries``).

When spending exceeds a budget its slice is dropped and a warning is returned
(one per overspent Vale, naming it). A budget that is 0 (no salary registered, no Vale recharge in force) produces
neither a slice nor a warning. Qt-free; persistence only through repositories.
"""

from dataclasses import dataclass
from enum import Enum

from sqlalchemy.orm import Session

from ui.dto import CategorySlice, GroupShare, PaymentMethodRef
from ui.formatting import centavos_to_reais_str
from ui.viewmodels.category_breakdown import load_breakdown
from ui.viewmodels.category_spending import (
    SpendEntry,
    category_label,
    color_index_for,
    format_tenths_of_percent,
    period_entries,
    split_tenths_of_percent,
    totals_by_category,
)
from ui.viewmodels.creditor_slices import creditor_slices
from ui.viewmodels.household_budget import (
    VoucherBudget,
    salary_total_cents,
    voucher_budgets,
)
from ui.viewmodels.payment_method_spending import (
    payment_color_index,
    payment_group_label,
    totals_by_payment_and_category,
    totals_by_payment_method,
)
from ui.viewmodels.unused_amounts import unused_amount
from ui.widgets.chart_palette import SALARY_UNUSED_COLOR, VOUCHER_UNUSED_COLOR

SALARY_UNUSED_LABEL = "Parte do Salário não usada"

# (slice label, color, word used in the overspend warning)
_Style = tuple[str, str, str]
_SALARY_STYLE: _Style = (SALARY_UNUSED_LABEL, SALARY_UNUSED_COLOR, "salário")


def voucher_unused_label(nickname: str) -> str:
    """Label of the unused slice of one Vale.

    Example:
        >>> voucher_unused_label("Alelo")
        'Parte do vale Alelo não usada'
    """
    return f"Parte do vale {nickname} não usada"


def _voucher_style(nickname: str) -> _Style:
    """Slice label, the shared Vale blue and the warning word for one Vale."""
    return (voucher_unused_label(nickname), VOUCHER_UNUSED_COLOR, f"vale {nickname}")


class ReportGrouping(Enum):
    """What the spending slices are grouped by (the blue slices stay either way)."""

    CATEGORY = "category"
    PAYMENT_METHOD = "payment_method"
    # What the user still owes, one slice per creditor (no salary/Vale blues).
    CREDITOR = "creditor"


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
    groups: tuple[GroupShare, ...] = ()


def split_spending(
    entries: list[SpendEntry], voucher_method_ids: frozenset[int], include_debtors: bool
) -> tuple[int, dict[int, int]]:
    """Return (spent on salary, spent per Vale payment method id) for the entries that count.

    A Vale with no spending is absent from the dict.

    Example:
        >>> split_spending(entries, frozenset({4}), include_debtors=False)
        (10000, {4: 2500})
    """
    salary = 0
    by_voucher: dict[int, int] = {}
    for entry in entries:
        if entry.expense.debtor_id is not None and not include_debtors:
            continue
        method_id = entry.expense.payment_method_id
        if method_id in voucher_method_ids:
            by_voucher[method_id] = by_voucher.get(method_id, 0) + entry.amount
        else:
            salary += entry.amount
    return salary, by_voucher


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
        if grouping is ReportGrouping.CREDITOR:
            return MonthReport(slices=self._to_slices(self._creditor_items(year, month)), warnings=[])
        entries = period_entries(self._session, year, month)
        items = self._spending_items(entries, grouping)
        warnings: list[str] = []
        for style, total, spent in self._budgets(entries, year, month, include_debtors):
            self._add_unused(items, warnings, style, total, spent)
        return MonthReport(slices=self._to_slices(items), warnings=warnings)

    def _budgets(
        self, entries: list[SpendEntry], year: int, month: int, include_debtors: bool
    ) -> list[tuple[_Style, int, int]]:
        """(style, available, spent) for the salary, then for each Vale by id."""
        vouchers: list[VoucherBudget] = voucher_budgets(self._session, year, month)
        method_ids = frozenset(voucher.payment_method_id for voucher in vouchers)
        spent_salary, spent_by_voucher = split_spending(entries, method_ids, include_debtors)
        salary = salary_total_cents(self._session, year, month)
        return [(_SALARY_STYLE, salary, spent_salary)] + [
            (
                _voucher_style(voucher.nickname),
                voucher.total_cents,
                spent_by_voucher.get(voucher.payment_method_id, 0),
            )
            for voucher in vouchers
        ]

    def _spending_items(
        self, entries: list[SpendEntry], grouping: ReportGrouping
    ) -> list[_Item]:
        """Spending slices grouped as requested, largest first."""
        if grouping is ReportGrouping.PAYMENT_METHOD:
            return self._payment_method_items(entries)
        return self._category_items(entries)

    def _creditor_items(self, year: int, month: int) -> list[_Item]:
        """One slice per creditor with something open in the competence month."""
        return [
            _Item(s.label, s.amount, s.color_index, groups=s.groups)
            for s in creditor_slices(self._session, year, month)
        ]

    def _payment_method_items(self, entries: list[SpendEntry]) -> list[_Item]:
        """Payment-method totals (card credit/debit apart), largest first."""
        methods = self._payment_methods
        totals = totals_by_payment_method(entries, methods)
        by_category = totals_by_payment_and_category(entries, methods)
        ranked = sorted(totals.items(), key=lambda pair: -pair[1])
        return [
            _Item(
                payment_group_label(group, methods),
                amount,
                payment_color_index(group, methods),
                groups=self._category_groups(by_category[group]),
            )
            for group, amount in ranked
        ]

    def _category_groups(self, by_category: dict[int, int]) -> tuple[GroupShare, ...]:
        """One dropdown row per category of a payment slice, largest first.

        The percent is of the slice total (not of the report). The dropdown
        stops at the category: no item groups or subgroups.
        """
        rows = sorted(
            (category_label(self._category_names, cid), cents)
            for cid, cents in by_category.items()
        )
        rows.sort(key=lambda row: -row[1])  # stable: ties stay by name
        shares = split_tenths_of_percent([cents for _, cents in rows])
        return tuple(
            GroupShare(
                label,
                cents,
                centavos_to_reais_str(cents),
                format_tenths_of_percent(share),
            )
            for (label, cents), share in zip(rows, shares)
        )

    def _category_items(self, entries: list[SpendEntry]) -> list[_Item]:
        """Category totals, largest first, each with its group dropdown rows."""
        totals = totals_by_category(entries)
        breakdown = load_breakdown(self._session, entries)
        ranked = sorted(totals.items(), key=lambda pair: -pair[1])
        return [
            _Item(
                category_label(self._category_names, category_id),
                amount,
                color_index_for(self._category_names, category_id),
                groups=breakdown.get(category_id, ()),
            )
            for category_id, amount in ranked
        ]

    @staticmethod
    def _add_unused(
        items: list[_Item],
        warnings: list[str],
        style: _Style,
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
                groups=item.groups,
            )
            for item, share in zip(items, shares)
        ]
