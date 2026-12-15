"""enable_name_filter: an editable QComboBox whose list filters while typing.

The filter keeps the rows whose name CONTAINS the typed text, ignoring case and
accents, and typed text is never inserted into the combo as a new entry.
"""

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QCompleter

from ui.windows._filter_combo import NameFilterModel, enable_name_filter

_NAMES: list[str] = ["Arroz", "Guisado de acém", "Acelga", "Chocolate"]


def _combo() -> tuple[QComboBox, NameFilterModel]:
    combo = QComboBox()
    for index, name in enumerate(_NAMES):
        combo.addItem(name, index + 1)
    return combo, enable_name_filter(combo)


def _shown(model: NameFilterModel) -> list[str]:
    return [model.index(row, 0).data() for row in range(model.rowCount())]


def test_the_combo_becomes_editable_without_inserting_typed_text(qt_app: object) -> None:
    combo, _ = _combo()

    assert combo.isEditable()
    assert combo.insertPolicy() == QComboBox.InsertPolicy.NoInsert


def test_an_empty_query_shows_every_name(qt_app: object) -> None:
    _, model = _combo()

    assert _shown(model) == _NAMES


def test_typing_filters_by_contains_ignoring_case_and_accents(qt_app: object) -> None:
    combo, model = _combo()
    combo.setEditText("")

    QTest.keyClicks(combo.lineEdit(), "ACEM")

    assert _shown(model) == ["Guisado de acém"]


def test_a_partial_text_keeps_every_match(qt_app: object) -> None:
    combo, model = _combo()
    combo.setEditText("")

    QTest.keyClicks(combo.lineEdit(), "ac")

    assert _shown(model) == ["Guisado de acém", "Acelga"]


def test_set_query_filters_directly(qt_app: object) -> None:
    _, model = _combo()

    model.set_query("choc")

    assert _shown(model) == ["Chocolate"]


def test_the_completer_shows_the_filtered_list_as_a_popup(qt_app: object) -> None:
    combo, model = _combo()

    completer = combo.lineEdit().completer()

    assert completer is not None
    assert completer.model() is model
    assert completer.completionMode() == QCompleter.CompletionMode.UnfilteredPopupCompletion
    assert completer.caseSensitivity() == Qt.CaseSensitivity.CaseInsensitive


def test_picking_a_suggestion_selects_that_combo_entry(qt_app: object) -> None:
    combo, _ = _combo()
    combo.setCurrentIndex(0)

    combo.lineEdit().completer().activated.emit("Chocolate")

    assert combo.currentData() == 4
    assert combo.currentText() == "Chocolate"


def test_typing_does_not_add_entries(qt_app: object) -> None:
    combo, _ = _combo()
    combo.setEditText("")

    # QTest.keyClicks only simulates ASCII keys; "ã" aborts the Qt process.
    QTest.keyClicks(combo.lineEdit(), "Feijao")
    QTest.keyClick(combo.lineEdit(), Qt.Key.Key_Return)

    assert combo.count() == len(_NAMES)
