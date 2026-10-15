"""Tests for logging configuration (desktop.logging_setup).

The app logs to a rotating file next to the executable: 5 MB per file, 3
backups, located via db.session.get_app_dir(). We patch get_app_dir to a
tmp_path so the test never writes into the real working directory, and inspect
the handler that gets attached to the root logger.
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest

from desktop.logging_setup import LOG_FILENAME, MAX_BYTES, BACKUP_COUNT, configure_logging


@pytest.fixture
def app_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point get_app_dir() at a throwaway directory for the duration of a test."""
    monkeypatch.setattr("desktop.logging_setup.get_app_dir", lambda: tmp_path)
    return tmp_path


@pytest.fixture(autouse=True)
def _restore_root_logger():
    """Snapshot and restore root logger handlers so tests stay independent."""
    root = logging.getLogger()
    original = root.handlers[:]
    original_level = root.level
    yield
    root.handlers[:] = original
    root.setLevel(original_level)


def _rotating_handler(logger: logging.Logger) -> RotatingFileHandler:
    handlers = [h for h in logger.handlers if isinstance(h, RotatingFileHandler)]
    assert len(handlers) == 1, "expected exactly one RotatingFileHandler"
    return handlers[0]


def test_configures_rotating_file_handler_in_app_dir(app_dir: Path) -> None:
    configure_logging()

    handler = _rotating_handler(logging.getLogger())
    assert Path(handler.baseFilename) == app_dir / LOG_FILENAME


def test_handler_uses_5mb_and_3_backups(app_dir: Path) -> None:
    configure_logging()

    handler = _rotating_handler(logging.getLogger())
    assert handler.maxBytes == MAX_BYTES == 5 * 1024 * 1024
    assert handler.backupCount == BACKUP_COUNT == 3


def test_handler_has_a_formatter(app_dir: Path) -> None:
    configure_logging()

    handler = _rotating_handler(logging.getLogger())
    assert handler.formatter is not None


def test_configure_logging_is_idempotent(app_dir: Path) -> None:
    """Calling it twice must not stack duplicate file handlers."""
    configure_logging()
    configure_logging()

    rotating = [
        h for h in logging.getLogger().handlers if isinstance(h, RotatingFileHandler)
    ]
    assert len(rotating) == 1
