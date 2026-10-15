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

    def show(self) -> None:
        self.shown = True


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

    def configure_logging(self) -> None:
        self.calls.append("configure_logging")

    def bootstrap_database(self) -> None:
        self.calls.append("bootstrap_database")

    def make_app(self, argv) -> _FakeApp:
        self.calls.append("make_app")
        self.app = _FakeApp(argv)
        return self.app

    def make_window(self) -> _FakeWindow:
        self.calls.append("make_window")
        return self.window


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch) -> _StartupSpy:
    spy = _StartupSpy()
    monkeypatch.setattr(main_module, "configure_logging", spy.configure_logging)
    monkeypatch.setattr(main_module, "bootstrap_database", spy.bootstrap_database)
    monkeypatch.setattr(main_module, "QApplication", spy.make_app)
    monkeypatch.setattr(main_module, "MainWindow", spy.make_window)
    return spy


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
