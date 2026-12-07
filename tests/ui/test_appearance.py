"""Tests for the global appearance settings (bigger base font)."""

from collections.abc import Iterator

import pytest
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from ui.appearance import (
    BASE_FONT_POINT_SIZE,
    EXPENSE_DIALOG_MIN_WIDTH,
    apply_base_font,
)


@pytest.fixture
def restored_app_font(qt_app: object) -> Iterator[QApplication]:
    """Give the shared QApplication back with its original font afterwards."""
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    original = QFont(app.font())
    yield app
    app.setFont(original)


def test_constants_have_the_agreed_defaults() -> None:
    assert BASE_FONT_POINT_SIZE == 12
    assert EXPENSE_DIALOG_MIN_WIDTH == 520


def test_apply_base_font_sets_the_point_size(restored_app_font: QApplication) -> None:
    apply_base_font(restored_app_font)

    assert restored_app_font.font().pointSize() == BASE_FONT_POINT_SIZE


def test_apply_base_font_keeps_the_font_family(restored_app_font: QApplication) -> None:
    family = restored_app_font.font().family()

    apply_base_font(restored_app_font)

    assert restored_app_font.font().family() == family
