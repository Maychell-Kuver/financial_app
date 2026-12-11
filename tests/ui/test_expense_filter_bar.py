"""ExpenseFilterBar: four combos, a result summary and the clear link."""

from ui.expense_filter import ExpenseFilter, FilterOptions
from ui.widgets.expense_filter_bar import ExpenseFilterBar

_OPTIONS = FilterOptions(
    payment_methods=("Nubank", "Pix"),
    categories=("Casa", "Mercado"),
    debtors=("Ana", "Beto"),
    statuses=("Pago", "Pendente"),
)


def _bar(qt_app: object) -> tuple[ExpenseFilterBar, list[ExpenseFilter]]:
    bar = ExpenseFilterBar()
    bar.set_options(_OPTIONS, ExpenseFilter())
    emitted: list[ExpenseFilter] = []
    bar.filter_changed.connect(emitted.append)
    return bar, emitted


def test_combos_start_on_todos_with_the_options_after_it(qt_app: object) -> None:
    bar, _ = _bar(qt_app)

    items = [bar.payment_combo.itemText(i) for i in range(bar.payment_combo.count())]

    assert items == ["Todos", "Nubank", "Pix"]
    assert bar.current_filter() == ExpenseFilter()


def test_choosing_a_value_emits_the_matching_filter(qt_app: object) -> None:
    bar, emitted = _bar(qt_app)

    bar.debtor_combo.setCurrentIndex(bar.debtor_combo.findText("Ana"))

    assert emitted == [ExpenseFilter(debtor="Ana")]


def test_two_choices_accumulate(qt_app: object) -> None:
    bar, emitted = _bar(qt_app)

    bar.debtor_combo.setCurrentIndex(bar.debtor_combo.findText("Ana"))
    bar.payment_combo.setCurrentIndex(bar.payment_combo.findText("Pix"))

    assert emitted[-1] == ExpenseFilter(payment_method="Pix", debtor="Ana")


def test_set_options_does_not_emit_and_keeps_the_selection(qt_app: object) -> None:
    bar, emitted = _bar(qt_app)
    bar.payment_combo.setCurrentIndex(bar.payment_combo.findText("Pix"))
    emitted.clear()

    bar.set_options(_OPTIONS, ExpenseFilter(payment_method="Pix"))

    assert emitted == []
    assert bar.payment_combo.currentText() == "Pix"


def test_a_value_missing_from_the_options_is_kept_selected(qt_app: object) -> None:
    bar, emitted = _bar(qt_app)

    bar.set_options(_OPTIONS, ExpenseFilter(debtor="Zeca"))

    assert bar.debtor_combo.currentText() == "Zeca"
    assert bar.current_filter() == ExpenseFilter(debtor="Zeca")
    assert emitted == []


def test_clear_link_is_hidden_without_an_active_filter(qt_app: object) -> None:
    bar, _ = _bar(qt_app)
    bar.set_result_count(3, 3, ExpenseFilter())

    assert bar.clear_button.isHidden() is True


def test_clear_link_shows_with_a_filter_and_resets_everything(qt_app: object) -> None:
    bar, emitted = _bar(qt_app)
    bar.payment_combo.setCurrentIndex(bar.payment_combo.findText("Pix"))
    bar.set_result_count(1, 3, ExpenseFilter(payment_method="Pix"))
    emitted.clear()

    assert bar.clear_button.isHidden() is False
    assert bar.clear_button.text() == "Limpar filtros"
    bar.clear_button.click()

    assert bar.current_filter() == ExpenseFilter()
    assert bar.payment_combo.currentText() == "Todos"
    assert emitted[-1] == ExpenseFilter()


def test_summary_counts_shown_and_total(qt_app: object) -> None:
    bar, _ = _bar(qt_app)

    bar.set_result_count(5, 23, ExpenseFilter(status="Pago"))

    assert bar.summary_label.text() == "Mostrando 5 de 23 gastos"


def test_summary_explains_when_nothing_matches(qt_app: object) -> None:
    bar, _ = _bar(qt_app)

    bar.set_result_count(0, 7, ExpenseFilter(debtor="Zeca"))

    assert "Nenhum gasto" in bar.summary_label.text()
    assert "Devedor: Zeca" in bar.summary_label.text()
    assert bar.clear_button.isHidden() is False


def test_zero_rows_without_a_filter_is_not_a_filter_message(qt_app: object) -> None:
    bar, _ = _bar(qt_app)

    bar.set_result_count(0, 0, ExpenseFilter())

    assert bar.summary_label.text() == "Mostrando 0 de 0 gastos"
