"""Rateio participant list: two columns, height fitted to the people, dialog grows.

The list used to be capped at 96 px (about 1.5 people visible). Now it lays the
people out in two columns, sizes itself to fit up to ``RATEIO_MAX_VISIBLE_ROWS``
rows without scrolling, and the dialog grows/shrinks when the rateio is toggled.
"""

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QListView,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyleOptionViewItem,
)
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import seed_person
from tests.ui.rateio_support import seed_rateio_refs
from ui.windows._rateio_participant_list import (
    RATEIO_COLUMNS,
    RATEIO_MAX_VISIBLE_ROWS,
    rateio_list_height,
)
from ui.windows.expense_dialog import ExpenseDialog

SessionFactory = sessionmaker[Session]
_ROW = 10  # arbitrary row height for the pure-function tests


@pytest.mark.parametrize(
    ("count", "expected_rows"),
    [(0, 0), (1, 1), (2, 1), (3, 2), (4, 2), (16, 8), (20, 8)],
)
def test_list_height_is_rows_of_two_capped_at_eight(count: int, expected_rows: int) -> None:
    height = rateio_list_height(count, _ROW, RATEIO_COLUMNS, RATEIO_MAX_VISIBLE_ROWS)

    assert height == expected_rows * _ROW


def test_layout_constants_have_the_agreed_defaults() -> None:
    assert RATEIO_COLUMNS == 2
    assert RATEIO_MAX_VISIBLE_ROWS == 8


def _seed_extra_debtors(
    session_factory: SessionFactory, count: int, prefix: str = "Devedor"
) -> None:
    for number in range(count):
        seed_person(session_factory, f"{prefix} {number:02d}", type="debtor")


def _shown_dialog(session_factory: SessionFactory, extra_debtors: int = 0) -> ExpenseDialog:
    """Dialog with Maychell + Richard + Sueli (+ extras), shown with rateio on."""
    seed_rateio_refs(session_factory)
    _seed_extra_debtors(session_factory, extra_debtors)
    dialog = ExpenseDialog(session_factory=session_factory)
    dialog.show()
    dialog.split_check.setChecked(True)
    _settle(dialog)
    return dialog


def _settle(dialog: ExpenseDialog) -> None:
    from PySide6.QtWidgets import QApplication

    QApplication.processEvents()
    dialog.split_list.doItemsLayout()
    QApplication.processEvents()


def test_list_flows_left_to_right_and_wraps(
    qt_app: object, session_factory: SessionFactory
) -> None:
    seed_rateio_refs(session_factory)
    dialog = ExpenseDialog(session_factory=session_factory)

    assert dialog.split_list.flow() == QListView.Flow.LeftToRight
    assert dialog.split_list.isWrapping()


def test_people_are_laid_out_two_per_row(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _shown_dialog(session_factory)
    rects = [dialog.split_list.visualItemRect(dialog.split_list.item(i)) for i in range(3)]

    assert rects[0].top() == rects[1].top()
    assert rects[1].left() > rects[0].left()
    assert rects[2].top() > rects[0].top()
    dialog.close()


def test_sixteen_people_fit_without_scrolling(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _shown_dialog(session_factory, extra_debtors=13)

    assert dialog.split_list.count() == 16
    assert dialog.split_list.verticalScrollBar().maximum() == 0
    assert dialog.split_list.height() > 96
    dialog.close()


def test_list_height_follows_the_number_of_people(
    qt_app: object, session_factory: SessionFactory
) -> None:
    small = _shown_dialog(session_factory)  # 3 people -> 2 rows
    small_height = small.split_list.height()
    small.close()
    _seed_extra_debtors(session_factory, 2)  # 5 people -> 3 rows

    bigger = ExpenseDialog(session_factory=session_factory)

    assert bigger.split_list.count() == 5
    assert bigger.split_list.height() > small_height


def test_list_height_stops_growing_after_the_row_cap(
    qt_app: object, session_factory: SessionFactory
) -> None:
    capped = _shown_dialog(session_factory, extra_debtors=13)  # 16 -> 8 rows
    capped_height = capped.split_list.height()
    capped.close()
    _seed_extra_debtors(session_factory, 4, prefix="Extra")  # 20 -> still 8 rows

    larger = ExpenseDialog(session_factory=session_factory)

    assert larger.split_list.count() == 20
    assert larger.split_list.height() == capped_height


def test_dialog_grows_when_rateio_is_checked_and_shrinks_back(
    qt_app: object, session_factory: SessionFactory
) -> None:
    seed_rateio_refs(session_factory)
    _seed_extra_debtors(session_factory, 5)
    dialog = ExpenseDialog(session_factory=session_factory)
    dialog.show()
    _settle(dialog)
    closed_height = dialog.height()

    dialog.split_check.setChecked(True)
    _settle(dialog)
    open_height = dialog.height()
    dialog.split_check.setChecked(False)
    _settle(dialog)

    assert open_height > closed_height
    assert dialog.height() < open_height
    dialog.close()


def _layout_state(dialog: ExpenseDialog) -> tuple[int, int, int, bool]:
    people = dialog.split_list
    grid = people.gridSize()
    return grid.width(), grid.height(), people.height(), people.verticalScrollBar().isVisible()


def test_layout_settles_instead_of_flipping_between_one_and_two_columns(
    qt_app: object, session_factory: SessionFactory
) -> None:
    """Regression: the grid followed the viewport width, which shrinks when the
    scrollbar appears, so the list flipped between 1 and 2 columns forever."""
    dialog = _shown_dialog(session_factory, extra_debtors=4)  # 7 people -> 4 rows
    first = _layout_state(dialog)

    states = []
    for _ in range(5):
        _settle(dialog)
        states.append(_layout_state(dialog))

    assert states == [first] * 5
    assert dialog.split_list.verticalScrollBar().maximum() == 0
    dialog.close()


def test_cell_width_ignores_whether_the_scrollbar_is_showing(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _shown_dialog(session_factory)  # 3 people, no scrollbar
    without_scroll = dialog.split_list.gridSize().width()
    _seed_extra_debtors(session_factory, 20)  # 23 people -> scrolls

    crowded = _shown_dialog_with_width(session_factory, dialog.split_list.width())

    assert crowded.split_list.verticalScrollBar().maximum() > 0
    assert crowded.split_list.gridSize().width() == without_scroll
    dialog.close()
    crowded.close()


def _shown_dialog_with_width(session_factory: SessionFactory, list_width: int) -> ExpenseDialog:
    dialog = ExpenseDialog(session_factory=session_factory)
    dialog.show()
    dialog.split_check.setChecked(True)
    _settle(dialog)
    assert dialog.split_list.width() == list_width
    return dialog


def test_names_are_not_elided(qt_app: object, session_factory: SessionFactory) -> None:
    dialog = _shown_dialog(session_factory, extra_debtors=4)
    people = dialog.split_list
    metrics = people.fontMetrics()

    for row in range(people.count()):
        item = people.item(row)
        text_width = metrics.horizontalAdvance(item.text())
        assert people.visualItemRect(item).width() > text_width, item.text()
    dialog.close()


def test_rows_refit_when_the_font_grows_after_the_list_is_built(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _shown_dialog(session_factory, extra_debtors=4)  # 7 people
    font = dialog.font()
    font.setPointSize(font.pointSize() + 6)

    dialog.setFont(font)
    _settle(dialog)

    assert dialog.split_list.verticalScrollBar().maximum() == 0
    dialog.close()


def _indicator_center(people: QListWidget, item: QListWidgetItem) -> QPoint:
    """Center of the item's check box, as the current style draws it."""
    option = QStyleOptionViewItem()
    people.initViewItemOption(option)
    option.rect = people.visualItemRect(item)
    option.features |= QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
    element = QStyle.SubElement.SE_ItemViewItemCheckIndicator
    return people.style().subElementRect(element, option, people).center()


def _name_point(people: QListWidget, item: QListWidgetItem) -> QPoint:
    """A point over the person's name, right of the check box."""
    rect = people.visualItemRect(item)
    indicator_right = _indicator_center(people, item).x() + 12
    return QPoint(indicator_right + 8, rect.center().y())


def _click(people: QListWidget, point: QPoint) -> None:
    QTest.mouseClick(people.viewport(), Qt.MouseButton.LeftButton, pos=point)


def test_clicking_the_name_toggles_the_person(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _shown_dialog(session_factory)
    people = dialog.split_list
    item = people.item(1)

    _click(people, _name_point(people, item))
    checked_after_one = item.checkState()
    _click(people, _name_point(people, item))

    assert checked_after_one == Qt.CheckState.Checked
    assert item.checkState() == Qt.CheckState.Unchecked
    dialog.close()


def test_clicking_the_box_toggles_only_once(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _shown_dialog(session_factory)
    people = dialog.split_list
    item = people.item(1)

    _click(people, _indicator_center(people, item))

    assert item.checkState() == Qt.CheckState.Checked
    dialog.close()


def test_clicking_the_name_refreshes_the_split_preview(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _shown_dialog(session_factory)
    dialog.amount_edit.setText("90,00")
    people = dialog.split_list
    item = people.item(1)

    _click(people, _name_point(people, item))

    assert item.text() in dialog.preview_label.text()
    dialog.close()


def test_checking_a_person_still_works_through_the_item_api(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _shown_dialog(session_factory)
    item = dialog.split_list.item(1)

    item.setCheckState(Qt.CheckState.Checked)

    assert item.checkState() == Qt.CheckState.Checked
    assert dialog.split_list.item(0).checkState() == Qt.CheckState.Checked
    dialog.close()
