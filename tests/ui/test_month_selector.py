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

from ui.widgets.month_selector import MonthSelector


def test_defaults_to_current_month_and_year(qt_app: object) -> None:
    """A freshly built selector reports the current month/year."""
    today = date.today()
    selector = MonthSelector()

    assert selector.selected_year() == today.year
    assert selector.selected_month() == today.month


def test_combo_lists_twelve_months_in_pt_br(qt_app: object) -> None:
    """The month combo offers all 12 months with pt-BR labels."""
    selector = MonthSelector()

    labels = [selector.month_combo.itemText(i) for i in range(selector.month_combo.count())]

    assert len(labels) == 12
    assert labels[0] == "Janeiro"
    assert labels[11] == "Dezembro"


def test_changing_month_emits_period_changed(qt_app: object) -> None:
    """Picking a different month emits period_changed with (year, month)."""
    today = date.today()
    selector = MonthSelector()
    captured: list[tuple[int, int]] = []
    selector.period_changed.connect(lambda year, month: captured.append((year, month)))

    target_month = 1 if today.month != 1 else 2
    selector.month_combo.setCurrentIndex(target_month - 1)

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
