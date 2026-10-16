"""MonthSelector — a thin month/year picker emitting period_changed.

The widget pairs a QComboBox of the 12 pt-BR months with a QSpinBox for the
year and emits ``period_changed(year, month)`` whenever either control
changes. It defaults to the current month/year and carries no business logic:
the window above it listens to the signal and asks a viewmodel to reload.

Serves Requirement 9.1 (month/year selector at the top), 9.5 (defaults to the
current period) and 10.1 (pt-BR labels). Qt lives here (a view), never in the
viewmodels.
"""

from datetime import date

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QSpinBox, QWidget

_MONTH_LABELS = (
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
)

_MIN_YEAR = 1900
_MAX_YEAR = 2200


class MonthSelector(QWidget):
    """A month/year picker that announces the selected period.

    Exposes ``month_combo`` (12 pt-BR months) and ``year_spin`` so the window
    can read or drive the selection, and emits ``period_changed(year, month)``
    on every change. Initial values are set before the change signals are
    connected, so construction never emits a spurious period_changed.

    Example:
        >>> selector = MonthSelector()
        >>> selector.period_changed.connect(lambda year, month: ...)
    """

    period_changed = Signal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the controls, seed the current period, then wire the signals."""
        super().__init__(parent)
        self.month_combo = QComboBox(self)
        self.year_spin = QSpinBox(self)
        self._build_layout()
        self._seed_current_period()
        self._connect_signals()

    def _build_layout(self) -> None:
        """Place the month combo and year spin side by side."""
        self.month_combo.addItems(list(_MONTH_LABELS))
        self.year_spin.setRange(_MIN_YEAR, _MAX_YEAR)
        layout = QHBoxLayout(self)
        layout.addWidget(self.month_combo)
        layout.addWidget(self.year_spin)

    def _seed_current_period(self) -> None:
        """Select today's month/year before any change signal is connected."""
        today = date.today()
        self.month_combo.setCurrentIndex(today.month - 1)
        self.year_spin.setValue(today.year)

    def _connect_signals(self) -> None:
        """Forward both control changes to period_changed."""
        self.month_combo.currentIndexChanged.connect(self._emit_period_changed)
        self.year_spin.valueChanged.connect(self._emit_period_changed)

    def _emit_period_changed(self) -> None:
        """Emit the current (year, month) selection."""
        self.period_changed.emit(self.selected_year(), self.selected_month())

    def selected_year(self) -> int:
        """Return the year currently chosen in the spin box."""
        return self.year_spin.value()

    def selected_month(self) -> int:
        """Return the 1-based month currently chosen in the combo."""
        return self.month_combo.currentIndex() + 1
