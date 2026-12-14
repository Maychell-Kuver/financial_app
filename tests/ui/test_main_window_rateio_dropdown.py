"""MainWindow: a rateio shows as one summary row that expands into its parts.

Seeded through the real save path: Maychell (owner) shares "Conta de luz"
(R$ 90,00) with Richard and Sueli, three parts of R$ 30,00.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.rateio_support import (
    expenses_of,
    rateio_draft,
    save_rateio,
    seed_rateio_refs,
)
from ui.expense_sort import COL_AMOUNT
from ui.windows.main_window import MainWindow

SessionFactory = sessionmaker[Session]
COL_NAME, COL_AMOUNT_TEXT, COL_DEBTOR, COL_STATUS_TEXT = 0, 2, 6, 7
SHARED = "Conta de luz"


class FakeEditDialog:
    """Named fake of the edit dialog: records the id, never opens a modal."""

    def __init__(self, installment_id: int, opened: list[int]) -> None:
        opened.append(installment_id)

    def exec(self) -> int:
        return 0


class FakeDeletePrompts:
    """Named fake of the delete questions: always agrees, records the calls."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def ask_scope(self, kind: str, parts: int) -> str:
        self.calls.append("ask_scope")
        return "all"

    def confirm(self, parts: int) -> bool:
        self.calls.append("confirm")
        return True

    def confirm_paid(self, paid_installments: int) -> bool:
        self.calls.append("confirm_paid")
        return True

    def show_errors(self, errors: list[str]) -> None:
        self.calls.append("show_errors")


def _window(session_factory: SessionFactory, **kwargs: object) -> MainWindow:
    window = MainWindow(session_factory=session_factory, **kwargs)
    window.selector.year_spin.setValue(2026)
    window.selector.set_month(12)
    return window


def _seeded_window(session_factory: SessionFactory, **kwargs: object) -> MainWindow:
    refs = seed_rateio_refs(session_factory)
    draft = rateio_draft(refs, debtors=["richard", "sueli"], name=SHARED, total=9_000)
    save_rateio(session_factory, draft)
    return _window(session_factory, **kwargs)


def _text(window: MainWindow, row: int, column: int) -> str:
    return window.table.item(row, column).text()


def _names(window: MainWindow) -> list[str]:
    return [
        _text(window, r, COL_NAME).strip(" ▸▾")
        for r in range(window.table.rowCount())
    ]


def _click(window: MainWindow, row: int) -> None:
    window.table.cellClicked.emit(row, COL_NAME)


def test_rateio_shows_as_one_collapsed_summary_row(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _seeded_window(session_factory)

    assert window.table.rowCount() == 1
    assert _text(window, 0, COL_NAME).startswith("▸")
    assert _names(window) == [SHARED]
    assert _text(window, 0, COL_AMOUNT_TEXT) == "R$ 90,00"
    # Column is "Pessoa": the summary lists every participant, owner included.
    assert _text(window, 0, COL_DEBTOR) == "Maychell; Richard; Sueli"
    assert _text(window, 0, COL_STATUS_TEXT).endswith(" de 3 pagas")


def test_clicking_the_summary_expands_the_parts(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _seeded_window(session_factory)

    _click(window, 0)

    assert window.table.rowCount() == 4
    assert _text(window, 0, COL_NAME).startswith("▾")
    assert _names(window) == [SHARED] * 4
    assert [_text(window, r, COL_AMOUNT_TEXT) for r in (1, 2, 3)] == ["R$ 30,00"] * 3
    people = {_text(window, r, COL_DEBTOR) for r in (1, 2, 3)}
    assert people == {"Maychell", "Richard", "Sueli"}


def test_child_rows_are_indented(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _seeded_window(session_factory)

    _click(window, 0)

    child = _text(window, 1, COL_NAME)
    assert child.startswith(" ") and not child.lstrip().startswith(("▸", "▾"))


def test_clicking_again_collapses(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _seeded_window(session_factory)

    _click(window, 0)
    _click(window, 0)

    assert window.table.rowCount() == 1
    assert _text(window, 0, COL_NAME).startswith("▸")


def test_clicking_a_child_row_does_not_toggle(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _seeded_window(session_factory)
    _click(window, 0)

    _click(window, 2)

    assert window.table.rowCount() == 4


def test_expansion_survives_reload_and_sorting(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _seeded_window(session_factory)
    _click(window, 0)

    window._reload(2026, 12)
    assert window.table.rowCount() == 4

    window.table.horizontalHeader().sectionClicked.emit(COL_AMOUNT)
    assert window.table.rowCount() == 4
    assert _text(window, 0, COL_NAME).startswith("▾")


def test_double_click_edits_the_first_part_from_the_summary(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _seeded_window(session_factory)
    opened: list[int] = []
    window._edit_dialog_factory = lambda i: FakeEditDialog(i, opened)
    _click(window, 0)
    first_child = window.table.item(1, 0).data(Qt.ItemDataRole.UserRole)

    window.table.cellDoubleClicked.emit(0, COL_NAME)

    assert opened == [first_child]


def test_double_click_on_a_child_edits_that_part(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _seeded_window(session_factory)
    opened: list[int] = []
    window._edit_dialog_factory = lambda i: FakeEditDialog(i, opened)
    _click(window, 0)
    third_id = window.table.item(3, 0).data(Qt.ItemDataRole.UserRole)

    window.table.cellDoubleClicked.emit(3, COL_NAME)

    assert opened == [third_id]


def test_a_real_double_click_leaves_the_state_unchanged(
    qt_app: object, session_factory: SessionFactory
) -> None:
    """Qt emits cellClicked on both releases of a double click: two toggles."""
    window = _seeded_window(session_factory)
    window._edit_dialog_factory = lambda i: FakeEditDialog(i, [])

    _click(window, 0)
    window.table.cellDoubleClicked.emit(0, COL_NAME)
    _click(window, 0)

    assert window.table.rowCount() == 1


def test_debtor_filter_groups_only_the_visible_part(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _seeded_window(session_factory)
    combo: QComboBox = window.filter_bar.debtor_combo

    combo.setCurrentIndex(combo.findText("Sueli"))

    assert window.table.rowCount() == 1
    assert _text(window, 0, COL_AMOUNT_TEXT) == "R$ 30,00"
    assert _text(window, 0, COL_DEBTOR) == "Sueli"
    assert _text(window, 0, COL_STATUS_TEXT).endswith(" de 1 pagas")
    _click(window, 0)
    assert window.table.rowCount() == 2


def test_totals_count_each_part_once(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _seeded_window(session_factory)
    _click(window, 0)

    summary = window.filter_bar.summary_label.text()

    assert summary.startswith("1 de 1 gastos - R$ 90,00")
    assert "R$ 180,00" not in summary


def test_deleting_from_the_summary_removes_the_whole_rateio(
    qt_app: object, session_factory: SessionFactory
) -> None:
    prompts = FakeDeletePrompts()
    window = _seeded_window(session_factory, delete_prompts=prompts)
    assert len(expenses_of(session_factory)) == 3

    window.table.selectRow(0)
    window.delete_action.trigger()

    assert expenses_of(session_factory) == []
    assert window.table.rowCount() == 0
