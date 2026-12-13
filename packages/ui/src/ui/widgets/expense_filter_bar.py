"""ExpenseFilterBar - the filter area above the expenses table, in two rows.

Top row: one combo per field (Forma de pagamento, Categoria, Devedor, Status,
each with "Todos"). Bottom row: one line with how many expenses are shown, their
total and the split per status, on the left, and a "Limpar filtros" link at the
right end that only appears while a filter is active. The bar holds no data of its own:
the window feeds it the options of the loaded month and listens to
``filter_changed``, so the filtering itself stays in ``ui.expense_filter``.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ui.expense_filter import (
    ExpenseFilter,
    FilterOptions,
    TotalsSummary,
    empty_message,
    format_totals,
    is_active,
)
from ui.sorting import sorted_alphabetically

_ALL_LABEL = "Todos"
_CLEAR_LABEL = "Limpar filtros"
# Link look for the clear button (flat, underlined, clickable cursor).
_LINK_STYLE = "QToolButton { border: none; color: #1a73e8; text-decoration: underline; }"


class ExpenseFilterBar(QWidget):
    """Four filter combos (top row) plus one-line summary and "Limpar filtros" (bottom row).

    Emits ``filter_changed(ExpenseFilter)`` when the user picks a value or
    clears the filters; ``set_options`` never emits, so reloading a month does
    not loop back into a refilter.

    Example:
        >>> bar = ExpenseFilterBar()
        >>> bar.filter_changed.connect(lambda chosen: ...)
    """

    filter_changed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the combos, the summary and the link, then wire the signals."""
        super().__init__(parent)
        self.payment_combo = QComboBox(self)
        self.category_combo = QComboBox(self)
        self.debtor_combo = QComboBox(self)
        self.status_combo = QComboBox(self)
        # What the summary text is built from; either setter can come first.
        self._shown = 0
        self._total = 0
        self._current = ExpenseFilter()
        self._totals = TotalsSummary(0, ())
        self.summary_label = self._build_summary_label()
        self.clear_button = self._build_clear_button()
        self._build_layout()
        self.set_options(FilterOptions((), (), (), ()), ExpenseFilter())
        self._connect_signals()

    def _build_summary_label(self) -> QLabel:
        """The one-line "X de Y gastos - total (per status)" label."""
        label = QLabel(self)
        label.setWordWrap(False)
        # Ignored: long text must not raise the bar's (or window's) minimum
        # width, which cancels showMaximized() on Windows; the label is simply
        # clipped when the window is narrower than the text.
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return label

    def _build_clear_button(self) -> QToolButton:
        """The link-looking control that resets every combo.

        A QToolButton on purpose: it is a link, not one of the action buttons
        of the old bottom bar that ``test_no_bottom_button_bar_remains`` bans.
        """
        button = QToolButton(self)
        button.setText(_CLEAR_LABEL)
        button.setAutoRaise(True)
        button.setStyleSheet(_LINK_STYLE)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.hide()
        return button

    def _combos(self) -> tuple[QComboBox, QComboBox, QComboBox, QComboBox]:
        """The combos in filter-field order."""
        return (
            self.payment_combo,
            self.category_combo,
            self.debtor_combo,
            self.status_combo,
        )

    def _build_layout(self) -> None:
        """Stack the combo row on top of the result row.

        Two rows so the minimum width is the wider row, not the sum of both.
        """
        layout = QVBoxLayout(self)
        layout.addLayout(self._build_combo_row())
        layout.addLayout(self._build_result_row())

    def _build_combo_row(self) -> QHBoxLayout:
        """First row: "label combo" pairs followed by a stretch."""
        row = QHBoxLayout()
        titled = zip(
            ("Forma de pagamento", "Categoria", "Devedor", "Status"),
            self._combos(),
            strict=True,
        )
        for title, combo in titled:
            row.addWidget(QLabel(title + ":", self))
            row.addWidget(combo)
        row.addStretch(1)
        return row

    def _build_result_row(self) -> QHBoxLayout:
        """Second row: summary on the left, clear link at the right end."""
        row = QHBoxLayout()
        # Stretch factor 1: an Ignored label has no size hint, so it needs its
        # own share of the free space or it would collapse to nothing.
        row.addWidget(self.summary_label, 1)
        row.addWidget(self.clear_button)
        return row

    def _connect_signals(self) -> None:
        """Any combo change or a click on the link announces the new filter."""
        for combo in self._combos():
            combo.currentIndexChanged.connect(self._emit_filter_changed)
        self.clear_button.clicked.connect(self._clear)

    def _emit_filter_changed(self) -> None:
        """Emit the filter the combos currently describe."""
        self.filter_changed.emit(self.current_filter())

    def _clear(self) -> None:
        """Put every combo back on "Todos" and announce the empty filter once."""
        for combo in self._combos():
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
        self._emit_filter_changed()

    def current_filter(self) -> ExpenseFilter:
        """The filter described by the combos ("Todos" means no restriction)."""
        chosen = [None if c.currentIndex() <= 0 else c.currentText() for c in self._combos()]
        return ExpenseFilter(*chosen)

    def set_options(self, options: FilterOptions, current: ExpenseFilter) -> None:
        """Refill the combos without emitting, keeping ``current`` selected.

        A chosen value missing from ``options`` (e.g. a debtor with no expense
        this month) is still listed and selected, so the filter stays visible
        and can be cleared on purpose.
        """
        values = (
            (options.payment_methods, current.payment_method),
            (options.categories, current.category),
            (options.debtors, current.debtor),
            (options.statuses, current.status),
        )
        for combo, (available, chosen) in zip(self._combos(), values, strict=True):
            _refill(combo, available, chosen)

    def set_result_count(
        self, shown: int, total: int, current: ExpenseFilter
    ) -> None:
        """Show "X de Y gastos - total (...)", or why nothing matches the filter."""
        self._shown, self._total, self._current = shown, total, current
        self._refresh_summary()
        self.clear_button.setVisible(is_active(current))

    def set_totals(self, summary: TotalsSummary) -> None:
        """Set the money of the rows on display, e.g. "R$ 90,00 (R$ 90,00 pagos)"."""
        self._totals = summary
        self._refresh_summary()

    def _refresh_summary(self) -> None:
        """Rebuild the summary text from the last count, filter and totals."""
        if self._shown == 0 and is_active(self._current):
            self.summary_label.setText(empty_message(self._current))
            return
        money = format_totals(self._totals)
        self.summary_label.setText(f"{self._shown} de {self._total} gastos - {money}")


def _refill(combo: QComboBox, available: tuple[str, ...], chosen: str | None) -> None:
    """Reset one combo to "Todos" + ``available`` and select ``chosen`` silently."""
    combo.blockSignals(True)
    combo.clear()
    entries = list(available)
    if chosen is not None and chosen not in available:
        entries.append(chosen)
    combo.addItem(_ALL_LABEL)  # "Todos" stays on top; the rest is A-Z
    combo.addItems(sorted_alphabetically(entries))
    combo.setCurrentIndex(0 if chosen is None else combo.findText(chosen))
    combo.blockSignals(False)
