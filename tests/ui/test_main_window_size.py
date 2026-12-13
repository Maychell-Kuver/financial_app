"""MainWindow size: it must open within the screen, never larger than it.

Regression guard for the window opening at the wrong size: the offscreen
screen stands in for the user's monitor, and the window is shown the way
``desktop.main`` shows it (maximized).
"""

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QApplication
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.edit_support import edit_draft, refs  # noqa: F401  (refs is a fixture)
from ui.expense_filter import TotalsSummary
from ui.viewmodels.expense_form import ExpenseFormViewModel
from ui.windows.main_window import MainWindow

SessionFactory = sessionmaker[Session]

_SMALLEST_SUPPORTED_SCREEN = QSize(1280, 720)


def _available_screen(window: MainWindow) -> QSize:
    return window.screen().availableGeometry().size()


def _shown_window(session_factory: SessionFactory) -> MainWindow:
    window = MainWindow(session_factory=session_factory)
    window.showMaximized()  # same call as desktop.main
    QApplication.processEvents()
    return window


def test_window_opens_no_larger_than_the_screen(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _shown_window(session_factory)
    screen = _available_screen(window)

    assert window.width() <= screen.width(), (window.size(), screen)
    assert window.height() <= screen.height(), (window.size(), screen)


def test_window_opens_filling_the_screen_when_maximized(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _shown_window(session_factory)
    screen = _available_screen(window)

    assert window.isMaximized()
    assert window.width() >= screen.width() * 0.95, (window.size(), screen)
    assert window.height() >= screen.height() * 0.95, (window.size(), screen)


def test_window_minimum_size_fits_the_screen(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = MainWindow(session_factory=session_factory)
    needed = window.minimumSizeHint()

    # Compared with a fixed size, not the offscreen screen: that screen is
    # 800x800 and does not stand in for a real monitor.
    assert needed.width() <= _SMALLEST_SUPPORTED_SCREEN.width(), (
        needed,
        _SMALLEST_SUPPORTED_SCREEN,
    )
    assert needed.height() <= _SMALLEST_SUPPORTED_SCREEN.height(), (
        needed,
        _SMALLEST_SUPPORTED_SCREEN,
    )


# 99_999_999 centavos = R$ 999.999,99 in each status: the widest total text.
_SHORT_SUMMARY = TotalsSummary(0, ())
_LONG_SUMMARY = TotalsSummary(
    299_999_997,
    (("Vencido", 99_999_999), ("Pendente", 99_999_999), ("Pago", 99_999_999)),
)


def _window_with_a_saved_expense(
    session_factory: SessionFactory, refs: dict[str, int]
) -> MainWindow:
    """Shown window over one expense saved through the real view model.

    Shown, because the layout only takes the total text into account while
    the window is visible.
    """
    result = ExpenseFormViewModel(session_factory).save(edit_draft(refs, "pix"))
    assert result.ok, result.errors
    window = MainWindow(session_factory=session_factory)
    assert window.filter_bar.summary_label.text() != ""
    return window


def test_a_long_total_does_not_raise_the_window_minimum_width(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    window = _window_with_a_saved_expense(session_factory, refs)

    window.filter_bar.set_totals(_SHORT_SUMMARY)
    short_width = window.minimumSizeHint().width()
    window.filter_bar.set_totals(_LONG_SUMMARY)
    # The long text only reaches the window minimum while it is shown.
    window.showMaximized()
    QApplication.processEvents()

    assert window.minimumSizeHint().width() == short_width


def test_window_minimum_width_with_a_long_total_fits_the_screen(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    window = _window_with_a_saved_expense(session_factory, refs)

    window.filter_bar.set_totals(_LONG_SUMMARY)
    window.showMaximized()
    QApplication.processEvents()

    # Fixed size, not the offscreen screen: it is 800 wide and the combo row
    # alone needs more, so it does not stand in for a real monitor.
    needed = window.minimumSizeHint().width()
    assert needed <= _SMALLEST_SUPPORTED_SCREEN.width(), (
        needed,
        _SMALLEST_SUPPORTED_SCREEN,
    )
