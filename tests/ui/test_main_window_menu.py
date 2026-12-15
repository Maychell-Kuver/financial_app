"""Headless Qt tests for the MainWindow menu bar.

The three actions ("Lançar gasto", "Cartões", "Pessoas") live in the top menu
bar, grouped as ``Gastos`` > ``Lançar gasto`` and ``Cadastros`` > ``Cartões``,
``Pessoas`` (in that order). There is no bottom button bar and no shortcut.
"""

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QPushButton
from sqlalchemy.orm import Session, sessionmaker

from ui.widgets.month_selector import MonthSelector
from ui.windows.main_window import MainWindow


def _top_menus(window: MainWindow) -> dict[str, QMenu]:
    """Map each top-level menu title to its QMenu (mnemonic '&' stripped)."""
    menus = window.menuBar().findChildren(QMenu)
    return {menu.title().replace("&", ""): menu for menu in menus}


def _action_texts(menu: QMenu) -> list[str]:
    """Texts of the menu's actions in display order."""
    return [action.text() for action in menu.actions()]


def test_menu_bar_has_gastos_and_cadastros_in_order(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)

    titles = [a.text().replace("&", "") for a in window.menuBar().actions()]

    assert titles == ["Gastos", "Cadastros"]


def test_gastos_menu_contains_launch_action(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)

    gastos = _top_menus(window)["Gastos"]

    assert _action_texts(gastos) == ["Lançar gasto"]
    assert gastos.actions()[0] is window.launch_action


def test_cadastros_menu_has_cards_then_vouchers_then_people(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    # Contract change (voucher-card feature): "Vales" now sits between "Cartões"
    # and "Pessoas". The cards/people positions and identities are still pinned.
    window = MainWindow(session_factory=session_factory)

    cadastros = _top_menus(window)["Cadastros"]

    # Category registration appends "Categorias" (pinned in the next test), so
    # this one now checks the first three positions only.
    assert _action_texts(cadastros)[:3] == ["Cartões", "Vales", "Pessoas"]
    assert cadastros.actions()[0] is window.cards_action
    assert cadastros.actions()[1] is window.vouchers_action
    assert cadastros.actions()[2] is window.people_action


def test_cadastros_menu_ends_with_categories(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    # Category registration feature: "Categorias" is appended after "Pessoas";
    # the expense-items feature then appends "Itens" after "Categorias".
    window = MainWindow(session_factory=session_factory)

    cadastros = _top_menus(window)["Cadastros"]

    assert _action_texts(cadastros) == [
        "Cartões", "Vales", "Pessoas", "Categorias", "Itens",
    ]
    assert cadastros.actions()[3] is window.categories_action


def test_actions_are_enabled_and_have_no_shortcut(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)
    actions: list[QAction] = [
        window.launch_action,
        window.cards_action,
        window.people_action,
    ]

    assert all(action.isEnabled() for action in actions)
    assert all(action.shortcut().isEmpty() for action in actions)


def test_no_bottom_button_bar_remains(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)

    # The month selector's own buttons are legitimate; only a bottom bar is banned.
    month_buttons = {
        b for s in window.findChildren(MonthSelector) for b in s.month_buttons
    }
    assert [b for b in window.findChildren(QPushButton) if b not in month_buttons] == []
    assert not hasattr(window, "launch_button")
    assert not hasattr(window, "cards_button")
    assert not hasattr(window, "people_button")
