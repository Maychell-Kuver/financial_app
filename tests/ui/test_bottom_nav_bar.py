"""Headless Qt tests for ui.widgets.bottom_nav_bar.BottomNavBar."""

from ui.widgets.bottom_nav_bar import BottomNavBar


def test_has_pt_br_labels(qt_app: object) -> None:
    bar = BottomNavBar()

    assert bar.expenses_button.text() == "Gastos"
    assert bar.reports_button.text() == "Relatórios"


def test_starts_on_expenses_tab(qt_app: object) -> None:
    bar = BottomNavBar()

    assert bar.current_index() == 0
    assert bar.expenses_button.isChecked()
    assert not bar.reports_button.isChecked()


def test_click_emits_tab_selected_with_index(qt_app: object) -> None:
    bar = BottomNavBar()
    received: list[int] = []
    bar.tab_selected.connect(received.append)

    bar.reports_button.click()
    bar.expenses_button.click()

    assert received == [1, 0]


def test_selection_is_exclusive(qt_app: object) -> None:
    bar = BottomNavBar()

    bar.reports_button.click()

    assert bar.current_index() == 1
    assert bar.reports_button.isChecked()
    assert not bar.expenses_button.isChecked()


def test_clicking_active_tab_keeps_it_checked(qt_app: object) -> None:
    bar = BottomNavBar()

    bar.expenses_button.click()

    assert bar.expenses_button.isChecked()
    assert bar.current_index() == 0


def test_set_current_updates_buttons_without_emitting(qt_app: object) -> None:
    bar = BottomNavBar()
    received: list[int] = []
    bar.tab_selected.connect(received.append)

    bar.set_current(1)

    assert bar.current_index() == 1
    assert received == []
