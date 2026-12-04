"""Tests for the app entrypoint (desktop.main).

main() is the glue the `financas` script calls. It must, in order:
    1. configure logging;
    2. bootstrap the database (migrate + seed-if-new);
    3. create the QApplication, show the MainWindow, and enter the event loop.

Qt is never really instantiated here — a QApplication/event loop would hang a
unit test. Instead the Qt collaborators are patched with named fakes so we can
assert the startup sequence and that main() returns the event loop's exit code.
"""

import pytest

from desktop import main as main_module
from desktop.main import main


class _FakeWindow:
    def __init__(self) -> None:
        self.shown = False
        self.maximized = False

    def show(self) -> None:
        self.shown = True

    def showMaximized(self) -> None:
        self.shown = True
        self.maximized = True


class _FakeApp:
    def __init__(self, _argv) -> None:
        self.exec_code = 0

    def exec(self) -> int:
        return self.exec_code


class _StartupSpy:
    """Records startup steps so their relative order can be asserted."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.window = _FakeWindow()
        self.app = None
        self.injected_session_factory = None
        self.font_applied_to: list[object] = []

    def apply_base_font(self, app: object) -> None:
        """Stand in for ui.appearance.apply_base_font (the fake app has no font)."""
        self.font_applied_to.append(app)

    def configure_logging(self) -> None:
        self.calls.append("configure_logging")

    def bootstrap_database(self) -> None:
        self.calls.append("bootstrap_database")

    def make_app(self, argv) -> _FakeApp:
        self.calls.append("make_app")
        self.app = _FakeApp(argv)
        return self.app

    def make_window(self, session_factory) -> _FakeWindow:
        """Stand in for ui.windows.MainWindow, capturing the injected factory.

        The real MainWindow takes an injected ``session_factory`` keyword so
        tests can bind it to a migrated engine; the fake records it so we can
        assert desktop.main wires one up from db.session.
        """
        self.calls.append("make_window")
        self.injected_session_factory = session_factory
        return self.window


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch) -> _StartupSpy:
    spy = _StartupSpy()
    monkeypatch.setattr(main_module, "configure_logging", spy.configure_logging)
    monkeypatch.setattr(main_module, "bootstrap_database", spy.bootstrap_database)
    monkeypatch.setattr(main_module, "QApplication", spy.make_app)
    monkeypatch.setattr(main_module, "MainWindow", spy.make_window)
    monkeypatch.setattr(main_module, "apply_base_font", spy.apply_base_font)
    return spy


def test_base_font_is_applied_to_the_application(spy: _StartupSpy) -> None:
    main()

    assert spy.font_applied_to == [spy.app]


def test_startup_sequence_order(spy: _StartupSpy) -> None:
    main()

    assert spy.calls == [
        "configure_logging",
        "bootstrap_database",
        "make_app",
        "make_window",
    ]


def test_logging_is_configured_before_bootstrap(spy: _StartupSpy) -> None:
    """So any error raised during bootstrap lands in the log file."""
    main()

    assert spy.calls.index("configure_logging") < spy.calls.index("bootstrap_database")


def test_database_is_ready_before_the_window_opens(spy: _StartupSpy) -> None:
    main()

    assert spy.calls.index("bootstrap_database") < spy.calls.index("make_window")


def test_main_window_is_shown(spy: _StartupSpy) -> None:
    main()

    assert spy.window.shown is True


def test_main_window_opens_maximized(spy: _StartupSpy) -> None:
    """The window fills the available screen area (maximized, not fullscreen)."""
    main()

    assert spy.window.maximized is True


def test_main_window_uses_the_ui_window() -> None:
    """desktop.main must drive the real ui.windows.MainWindow, not a placeholder.

    Inspects the unpatched module (no ``spy`` fixture, which would replace
    MainWindow) to prove the import points at ui.windows.
    """
    from ui.windows import MainWindow as UiMainWindow

    assert main_module.MainWindow is UiMainWindow


def test_main_injects_a_callable_session_factory(spy: _StartupSpy) -> None:
    """main() builds a db.session factory and injects it into the window.

    A factory is a callable that yields a Session; here we only assert one was
    injected and that it is callable, so the window is bound to a real database.
    """
    main()

    assert spy.injected_session_factory is not None
    assert callable(spy.injected_session_factory)


def test_main_returns_the_event_loop_exit_code(
    spy: _StartupSpy, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _make_app_exiting_with_7(argv) -> _FakeApp:
        spy.calls.append("make_app")
        app = _FakeApp(argv)
        app.exec_code = 7
        spy.app = app
        return app

    monkeypatch.setattr(main_module, "QApplication", _make_app_exiting_with_7)

    assert main() == 7
