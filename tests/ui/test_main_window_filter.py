"""MainWindow: the multi-field filter above the expenses table."""

from datetime import date

from PySide6.QtWidgets import QComboBox
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import CategoryRepository
from tests.ui.delete_support import counts
from tests.ui.edit_support import (  # noqa: F401  (refs is a fixture)
    edit_draft,
    installment_ids,
    refs,
)
from tests.ui.test_main_window_delete import FakeDeletePrompts
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel
from ui.windows.main_window import MainWindow

SessionFactory = sessionmaker[Session]
DECEMBER_DUE = date(2026, 12, 20)


class FakeEditDialog:
    """Named fake of the edit dialog: records the id, never opens a modal."""

    def __init__(self, installment_id: int, opened: list[int]) -> None:
        opened.append(installment_id)

    def exec(self) -> int:
        return 0


def _second_category(session_factory: SessionFactory) -> int:
    with unit_of_work(session_factory) as session:
        return CategoryRepository(session).add(name="Lazer", requires_debtor=False)


def _save(
    session_factory: SessionFactory,
    refs: dict[str, int],
    method: str,
    name: str,
    category_id: int | None = None,
    due: date = date(2026, 11, 20),
) -> int:
    draft = edit_draft(refs, method, name=name, category_id=category_id, due=due)
    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors
    assert result.expense_id is not None
    return result.expense_id


def _window(session_factory: SessionFactory, **kwargs: object) -> MainWindow:
    window = MainWindow(session_factory=session_factory, **kwargs)
    window.selector.year_spin.setValue(2026)
    window.selector.set_month(11)
    return window


def _pick(combo: QComboBox, text: str) -> None:
    combo.setCurrentIndex(combo.findText(text))


def _names(window: MainWindow) -> list[str]:
    table = window.table
    return [table.item(row, 0).text() for row in range(table.rowCount())]


def test_filtering_by_payment_method_reduces_the_rows(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    _save(session_factory, refs, "pix", "Compra pix")
    _save(session_factory, refs, "boleto", "Compra boleto")
    window = _window(session_factory)

    _pick(window.filter_bar.payment_combo, "Pix")

    assert _names(window) == ["Compra pix"]
    assert window.filter_bar.summary_label.text().startswith("1 de 2 gastos - R$ 90,00 (")


def test_two_filters_are_combined(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    lazer = _second_category(session_factory)
    _save(session_factory, refs, "pix", "Pix mercado")
    _save(session_factory, refs, "pix", "Pix lazer", category_id=lazer)
    _save(session_factory, refs, "boleto", "Boleto lazer", category_id=lazer)
    window = _window(session_factory)

    _pick(window.filter_bar.payment_combo, "Pix")
    _pick(window.filter_bar.category_combo, "Lazer")

    assert _names(window) == ["Pix lazer"]


def test_options_are_listed_alphabetically(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    _save(session_factory, refs, "pix", "a")
    _save(session_factory, refs, "boleto", "b")
    _save(session_factory, refs, "cash", "c")
    combo = _window(session_factory).filter_bar.payment_combo

    items = [combo.itemText(i) for i in range(combo.count())]

    assert items == ["Todos", "Boleto", "Dinheiro", "Pix"]


def test_the_filter_survives_a_month_change_and_can_be_cleared(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    _save(session_factory, refs, "pix", "Pix novembro")
    _save(session_factory, refs, "boleto", "Boleto dezembro", due=DECEMBER_DUE)
    window = _window(session_factory)
    _pick(window.filter_bar.payment_combo, "Pix")

    window.selector.set_month(12)

    bar = window.filter_bar
    assert bar.payment_combo.currentText() == "Pix"
    assert window.table.rowCount() == 0
    assert "Nenhum gasto" in bar.summary_label.text()
    assert "Forma de pagamento: Pix" in bar.summary_label.text()
    assert bar.clear_button.isHidden() is False
    bar.clear_button.click()
    assert _names(window) == ["Boleto dezembro"]
    assert bar.payment_combo.currentText() == "Todos"


def test_deleting_keeps_the_filter_and_the_other_rows(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    _save(session_factory, refs, "pix", "Compra pix")
    _save(session_factory, refs, "boleto", "Compra boleto")
    window = _window(session_factory, delete_prompts=FakeDeletePrompts())
    _pick(window.filter_bar.payment_combo, "Pix")

    window.table.selectRow(0)
    window.delete_action.trigger()

    assert window.filter_bar.payment_combo.currentText() == "Pix"
    assert window.table.rowCount() == 0
    assert counts(session_factory)[0] == 1  # the boleto expense is untouched


def test_double_click_edits_the_row_shown_not_the_row_in_the_period(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    _save(session_factory, refs, "pix", "Compra pix")
    boleto_id = _save(session_factory, refs, "boleto", "Compra boleto")
    opened: list[int] = []
    window = _window(
        session_factory,
        edit_dialog_factory=lambda installment_id: FakeEditDialog(
            installment_id, opened
        ),
    )
    _pick(window.filter_bar.payment_combo, "Boleto")

    window._on_row_double_clicked(0, 0)

    assert opened == installment_ids(session_factory, boleto_id)


def test_total_without_a_filter_is_the_whole_month(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    _save(session_factory, refs, "pix", "Compra pix")
    _save(session_factory, refs, "boleto", "Compra boleto")

    window = _window(session_factory)

    assert window.filter_bar.summary_label.text().startswith("2 de 2 gastos - R$ 180,00 (")


def test_total_follows_the_filter(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    _save(session_factory, refs, "pix", "Compra pix")
    _save(session_factory, refs, "boleto", "Compra boleto")
    window = _window(session_factory)

    _pick(window.filter_bar.payment_combo, "Pix")

    assert window.filter_bar.summary_label.text().startswith("1 de 2 gastos - R$ 90,00 (")
    window.filter_bar.clear_button.click()
    assert window.filter_bar.summary_label.text().startswith("2 de 2 gastos - R$ 180,00 (")


def test_total_is_zero_when_the_filter_matches_nothing(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    _save(session_factory, refs, "pix", "Pix novembro")
    window = _window(session_factory)
    _pick(window.filter_bar.payment_combo, "Pix")

    window.selector.set_month(12)

    assert window.filter_bar.summary_label.text().startswith("Nenhum gasto")


def test_total_changes_with_the_month(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    _save(session_factory, refs, "boleto", "Boleto novembro")
    _save(session_factory, refs, "boleto", "Boleto dezembro", due=DECEMBER_DUE)
    window = _window(session_factory)

    window.selector.set_month(12)

    assert window.filter_bar.summary_label.text().startswith("1 de 1 gastos - R$ 90,00 (")
