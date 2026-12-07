"""Headless Qt tests for ui.widgets.month_selector.MonthSelector.

MonthSelector is a thin widget: a QComboBox of the 12 pt-BR months plus a
QSpinBox for the year. It emits ``period_changed(year, month)`` whenever either
control changes and defaults to the current month/year on construction. These
tests capture the signal with a plain list slot and assert the payload, keeping
to the wiring (does changing X emit the right (year, month)) rather than pixels.

Covers Requirement 9.1 (month/year selector at the top) and 9.5 (defaults to
the current month/year), 10.1 (pt-BR labels).
"""

from datetime import date

import pytest

from ui.widgets.month_selector import MonthSelector

_YEAR_TEXT_PADDING = 16


def test_defaults_to_current_month_and_year(qt_app: object) -> None:
    """A freshly built selector reports the current month/year."""
    today = date.today()
    selector = MonthSelector()

    assert selector.selected_year() == today.year
    assert selector.selected_month() == today.month


def test_buttons_show_three_letter_month_abbreviations(qt_app: object) -> None:
    """The selector offers 12 buttons labelled with pt-BR 3-letter months."""
    selector = MonthSelector()

    labels = [button.text() for button in selector.month_buttons]

    assert labels == [
        "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
        "Jul", "Ago", "Set", "Out", "Nov", "Dez",
    ]


def test_only_current_month_button_is_checked_initially(qt_app: object) -> None:
    """Exactly the button of the current month starts checked."""
    selector = MonthSelector()

    checked = [i + 1 for i, b in enumerate(selector.month_buttons) if b.isChecked()]

    assert checked == [date.today().month]


def test_clicking_a_button_emits_and_keeps_selection_exclusive(qt_app: object) -> None:
    """Clicking a month emits (year, month) and leaves only that button checked."""
    today = date.today()
    selector = MonthSelector()
    captured: list[tuple[int, int]] = []
    selector.period_changed.connect(lambda year, month: captured.append((year, month)))
    target_month = 1 if today.month != 1 else 2

    selector.month_buttons[target_month - 1].click()

    assert captured == [(today.year, target_month)]
    checked = [i + 1 for i, b in enumerate(selector.month_buttons) if b.isChecked()]
    assert checked == [target_month]


def test_clicking_the_selected_button_keeps_it_checked(qt_app: object) -> None:
    """Clicking the already selected month neither unchecks it nor emits."""
    selector = MonthSelector()
    captured: list[tuple[int, int]] = []
    selector.period_changed.connect(lambda year, month: captured.append((year, month)))

    selector.month_buttons[date.today().month - 1].click()

    assert captured == []
    assert selector.selected_month() == date.today().month


def test_set_month_emits_and_updates_selection(qt_app: object) -> None:
    """set_month(m) selects the month and emits period_changed once."""
    today = date.today()
    selector = MonthSelector()
    captured: list[tuple[int, int]] = []
    selector.period_changed.connect(lambda year, month: captured.append((year, month)))
    target_month = 1 if today.month != 1 else 2

    selector.set_month(target_month)

    assert selector.selected_month() == target_month
    assert captured == [(today.year, target_month)]


def test_set_month_to_current_selection_does_not_emit(qt_app: object) -> None:
    """Re-selecting the already selected month emits nothing."""
    selector = MonthSelector()
    captured: list[tuple[int, int]] = []
    selector.period_changed.connect(lambda year, month: captured.append((year, month)))

    selector.set_month(date.today().month)

    assert captured == []


@pytest.mark.parametrize("month", [0, 13, -1])
def test_set_month_rejects_out_of_range(qt_app: object, month: int) -> None:
    """An invalid month raises ValueError naming the value and the 1..12 range."""
    selector = MonthSelector()

    with pytest.raises(ValueError, match=rf"(?s)(?=.*1)(?=.*12)(?=.*{month})"):
        selector.set_month(month)


def test_construction_emits_nothing(
    qt_app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Seeding the current period happens before the signal is connected."""
    calls: list[int] = []
    monkeypatch.setattr(MonthSelector, "_emit_period_changed", lambda self: calls.append(1))

    MonthSelector()

    assert calls == []

def test_buttons_fill_the_row_with_similar_widths(qt_app: object) -> None:
    """Month buttons share the width equally and outweigh the year spin."""
    selector = MonthSelector()
    selector.resize(900, 40)
    selector.show()
    qt_app.processEvents()  # type: ignore[attr-defined]

    widths = [button.width() for button in selector.month_buttons]

    assert max(widths) - min(widths) <= 2
    assert sum(widths) > selector.year_spin.width()

def test_changing_month_emits_period_changed(qt_app: object) -> None:
    """Picking a different month emits period_changed with (year, month)."""
    today = date.today()
    selector = MonthSelector()
    captured: list[tuple[int, int]] = []
    selector.period_changed.connect(lambda year, month: captured.append((year, month)))

    target_month = 1 if today.month != 1 else 2
    selector.set_month(target_month)

    assert captured
    assert captured[-1] == (today.year, target_month)


def test_changing_year_emits_period_changed(qt_app: object) -> None:
    """Changing the year spin emits period_changed with the new year."""
    today = date.today()
    selector = MonthSelector()
    captured: list[tuple[int, int]] = []
    selector.period_changed.connect(lambda year, month: captured.append((year, month)))

    selector.year_spin.setValue(today.year + 1)

    assert captured
    assert captured[-1] == (today.year + 1, today.month)


@pytest.mark.parametrize("width", [900, 500])
def test_year_spin_is_wide_enough_for_four_digits(qt_app: object, width: int) -> None:
    """The year field shows all four digits (even 2200), wide or narrow window."""
    selector = MonthSelector()
    selector.resize(width, 40)
    selector.show()
    qt_app.processEvents()  # type: ignore[attr-defined]

    text_width = selector.year_spin.fontMetrics().horizontalAdvance("2200")
    # The inner QLineEdit spends some pixels on frame, margins and the cursor.
    needed = text_width + _YEAR_TEXT_PADDING

    assert selector.year_spin.lineEdit().width() >= needed
