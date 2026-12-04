"""BottomNavBar — two exclusive tabs ("Gastos", "Relatórios") at the window bottom."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QSizePolicy, QToolButton, QWidget

_EXPENSES_INDEX = 0
_REPORTS_INDEX = 1

_STYLE = (
    "QToolButton { padding: 8px; border: none; }"
    "QToolButton:checked { font-weight: bold; border-top: 3px solid #4e79a7; }"
)


class BottomNavBar(QWidget):
    """Tab bar emitting ``tab_selected(index)`` when the user picks a tab.

    Index 0 is "Gastos" (default), 1 is "Relatórios". ``set_current`` changes
    the highlighted tab programmatically without emitting.

    Example:
        >>> bar = BottomNavBar()
        >>> bar.tab_selected.connect(lambda index: ...)
    """

    tab_selected = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.expenses_button = self._make_button("Gastos")
        self.reports_button = self._make_button("Relatórios")
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._group.addButton(self.expenses_button, _EXPENSES_INDEX)
        self._group.addButton(self.reports_button, _REPORTS_INDEX)
        self.expenses_button.setChecked(True)
        self._build_layout()
        self._group.idClicked.connect(self.tab_selected)

    def _make_button(self, label: str) -> QToolButton:
        """Create a checkable tab button."""
        button = QToolButton(self)
        button.setText(label)
        button.setCheckable(True)
        button.setAutoRaise(True)
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        button.setStyleSheet(_STYLE)
        return button

    def _build_layout(self) -> None:
        """Place the tabs side by side, sharing the width equally."""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.expenses_button)
        layout.addWidget(self.reports_button)

    def current_index(self) -> int:
        """Return the index of the checked tab."""
        return self._group.checkedId()

    def set_current(self, index: int) -> None:
        """Check the tab at ``index`` without emitting ``tab_selected``."""
        button = self._group.button(index)
        if button is None:
            raise ValueError(f"Aba inválida: {index!r}. Esperado: 0 ou 1.")
        button.setChecked(True)
