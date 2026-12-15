"""Editable QComboBox whose suggestion list filters while the user types.

The suggestions keep the entries whose name CONTAINS the typed text, ignoring
case and accents ("acem" finds "Guisado de acém"). Typed text is never inserted
as a combo entry: the items window decides what a new name means.
"""

from PySide6.QtCore import QModelIndex, QObject, QPersistentModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtWidgets import QComboBox, QCompleter

from core.services.names import normalize_name


class NameFilterModel(QSortFilterProxyModel):
    """Proxy over a combo's model keeping the rows whose name contains the query.

    Example:
        >>> model = NameFilterModel()
        >>> model.set_query("acem")
    """

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._query = ""

    def set_query(self, text: str) -> None:
        """Filter by ``text`` (normalized); an empty text shows every row."""
        # begin/endFilterChange replace invalidateFilter(), deprecated in Qt 6.10.
        self.beginFilterChange()
        self._query = normalize_name(text)
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(
        self, source_row: int, source_parent: QModelIndex | QPersistentModelIndex
    ) -> bool:
        index = self.sourceModel().index(source_row, 0, source_parent)
        name = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        return self._query in normalize_name(name)


def _select_text(combo: QComboBox, text: str) -> None:
    """Make the picked suggestion the combo's current entry (keeps its data)."""
    index = combo.findText(text)
    if index >= 0:
        combo.setCurrentIndex(index)


def enable_name_filter(combo: QComboBox) -> NameFilterModel:
    """Make ``combo`` editable with a filter-as-you-type popup; return the filter.

    The completer is set on the line edit (not with ``QComboBox.setCompleter``)
    because the combo would map the proxy row back to the wrong entry.

    Example:
        >>> product_filter = enable_name_filter(QComboBox())
    """
    combo.setEditable(True)
    combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    model = NameFilterModel(combo)
    model.setSourceModel(combo.model())
    completer = QCompleter(model, combo)
    completer.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
    completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    completer.activated.connect(lambda text: _select_text(combo, text))
    combo.lineEdit().setCompleter(completer)
    combo.lineEdit().textEdited.connect(model.set_query)
    return model
