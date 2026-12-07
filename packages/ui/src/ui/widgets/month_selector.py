"""MonthSelector — a thin month/year picker emitting period_changed.

The widget pairs a row of 12 exclusive, checkable buttons (pt-BR 3-letter month
abbreviations, equal width, filling the row) with a QSpinBox for the year and
emits ``period_changed(year, month)`` whenever either control changes. It
defaults to the current month/year and carries no business logic: the window
above it listens to the signal and asks a viewmodel to reload.

Serves Requirement 9.1 (month/year selector at the top), 9.5 (defaults to the
current period) and 10.1 (pt-BR labels). Qt lives here (a view), never in the
viewmodels.
"""

from datetime import date

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QWidget,
)

_MONTH_ABBREVIATIONS: tuple[str, ...] = (
    "Jan",
    "Fev",
    "Mar",
    "Abr",
    "Mai",
    "Jun",
    "Jul",
    "Ago",
    "Set",
    "Out",
    "Nov",
    "Dez",
)

_MIN_YEAR = 1900
_MAX_YEAR = 2200
# Extra pixels for the spin's inner line edit (frame, margins, cursor); without
# them the style's own size hint clips the last digit ("202" instead of "2026").
_YEAR_TEXT_PADDING = 16


class MonthSelector(QWidget):
    """A month/year picker that announces the selected period.

    Exposes ``month_buttons`` (12 exclusive pt-BR abbreviation buttons) and
    ``year_spin`` so the window can read or drive the selection (``set_month``
    drives the months), and emits ``period_changed(year, month)`` on every
    change. Initial values are set before the change signals are connected, so
    construction never emits a spurious period_changed.

    Example:
        >>> selector = MonthSelector()
        >>> selector.period_changed.connect(lambda year, month: ...)
        >>> selector.set_month(3)
    """

    period_changed = Signal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the controls, seed the current period, then wire the signals."""
        super().__init__(parent)
        self._month_group = QButtonGroup(self)
        self._month_group.setExclusive(True)
        self.month_buttons: tuple[QPushButton, ...] = self._build_month_buttons()
        self.year_spin = QSpinBox(self)
        self._build_layout()
        self._seed_current_period()
        self._connect_signals()

    def _build_month_buttons(self) -> tuple[QPushButton, ...]:
        """Create one checkable button per month, registered in the exclusive group."""
        buttons: list[QPushButton] = []
        for index, label in enumerate(_MONTH_ABBREVIATIONS):
            button = QPushButton(label, self)
            button.setCheckable(True)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self._month_group.addButton(button, index + 1)
            buttons.append(button)
        return tuple(buttons)

    def _build_layout(self) -> None:
        """Spread the month buttons equally, with the year spin fixed at the right."""
        self.year_spin.setRange(_MIN_YEAR, _MAX_YEAR)
        layout = QHBoxLayout(self)
        for button in self.month_buttons:
            layout.addWidget(button, 1)
        self._fit_year_width()
        layout.addWidget(self.year_spin, 0)

    def _fit_year_width(self) -> None:
        """Make the year spin wide enough for all four digits, whatever the font."""
        self.year_spin.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.year_spin.setFixedWidth(self.year_spin.sizeHint().width() + _YEAR_TEXT_PADDING)

    def _seed_current_period(self) -> None:
        """Select today's month/year before any change signal is connected."""
        today = date.today()
        self.month_buttons[today.month - 1].setChecked(True)
        self.year_spin.setValue(today.year)

    def _connect_signals(self) -> None:
        """Forward both control changes to period_changed.

        Only the toggle that turns a button on is forwarded: switching months
        also toggles the previous button off, which would emit twice.
        """
        self._month_group.idToggled.connect(self._on_month_toggled)
        self.year_spin.valueChanged.connect(self._emit_period_changed)

    def _on_month_toggled(self, _month: int, checked: bool) -> None:
        """Emit period_changed when a month button becomes checked."""
        if checked:
            self._emit_period_changed()
    def _emit_period_changed(self) -> None:
        """Emit the current (year, month) selection."""
        self.period_changed.emit(self.selected_year(), self.selected_month())

    def selected_year(self) -> int:
        """Return the year currently chosen in the spin box."""
        return self.year_spin.value()

    def selected_month(self) -> int:
        """Return the 1-based month of the checked button."""
        return self._month_group.checkedId()

    def set_month(self, month: int) -> None:
        """Select ``month`` (1..12); emits period_changed only if it changes.

        Example:
            >>> MonthSelector().set_month(3)
        """
        if not 1 <= month <= 12:
            raise ValueError(f"month must be between 1 and 12, got {month!r}")
        self.month_buttons[month - 1].setChecked(True)
