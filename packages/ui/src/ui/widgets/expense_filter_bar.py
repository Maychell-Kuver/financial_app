"""ExpenseFilterBar - the filter area above the expenses table, in two rows.

Top row: one combo per field (Forma de pagamento, Categoria, Devedor, Status,
each with "Todos"). Bottom row: a summary of how many expenses are shown and a
"Limpar filtros" link that only appears while a filter is
active. The totals sit at the right end of the top row. The bar holds no data of its own:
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
    """Four filter combos (top row) (top row, with the total at its right end) plus summary and "Limpar filtros" (bottom row).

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
        self.summary_label = QLabel(self)
        self.total_label = QLabel(self)
        # Without wrapping, the label's full text width raised the window's
        # minimum width during show() and cancelled showMaximized() on Windows.
        self.total_label.setWordWrap(True)
        # Ignored: the text width never counts toward the bar's (or window's)
        # minimum width; the label just wraps inside whatever space is free.
        self.total_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.total_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.clear_button = self._build_clear_button()
        self._build_layout()
        self.set_options(FilterOptions((), (), (), ()), ExpenseFilter())
        self._connect_signals()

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
        """First row: "label combo" pairs, a stretch, then the total on the right."""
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
        # High stretch factor: an Ignored label has no size hint, so without its
        # own share it would collapse next to the stretch; this gives it nearly
        # all of the free space on the right.
        row.addWidget(
            self.total_label,
            100,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )
        return row

    def _build_result_row(self) -> QHBoxLayout:
        """Second row: summary on the left, clear link on the right."""
        row = QHBoxLayout()
        row.addWidget(self.summary_label)
        row.addStretch(1)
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
        """Show "Mostrando X de Y gastos", or why nothing matches the filter."""
        active = is_active(current)
        if shown == 0 and active:
            self.summary_label.setText(empty_message(current))
        else:
            self.summary_label.setText(f"Mostrando {shown} de {total} gastos")
        self.clear_button.setVisible(active)

    def set_totals(self, summary: TotalsSummary) -> None:
        """Show the money of the rows on display, e.g. "Total: R$ 90,00 (Pago R$ 90,00)"."""
        self.total_label.setText(format_totals(summary))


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
