"""ExpenseFilterBar: four combos, a result summary and the clear link."""

from ui.expense_filter import (
    ExpenseFilter,
    FilterOptions,
    TotalsSummary,
    format_totals,
)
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


def test_set_totals_fills_the_total_label(qt_app: object) -> None:
    bar, _ = _bar(qt_app)

    bar.set_totals(TotalsSummary(15_000, (("Pago", 15_000),)))

    assert bar.total_label.text() == "Total: R$ 150,00 (Pago R$ 150,00)"


def test_set_totals_leaves_the_summary_untouched(qt_app: object) -> None:
    bar, _ = _bar(qt_app)
    bar.set_result_count(5, 23, ExpenseFilter(status="Pago"))

    bar.set_totals(TotalsSummary(0, ()))

    assert bar.summary_label.text() == "Mostrando 5 de 23 gastos"
    assert bar.total_label.text() == "Total: R$ 0,00"

# 99_999_999 centavos = R$ 999.999,99 in each status: the widest text the bar can show.
_LONG_SUMMARY = TotalsSummary(
    299_999_997,
    (("Vencido", 99_999_999), ("Pendente", 99_999_999), ("Pago", 99_999_999)),
)
_LONG_TOTAL = format_totals(_LONG_SUMMARY)
_SHORT_SUMMARY = TotalsSummary(0, ())


def test_a_long_total_does_not_widen_the_bar(qt_app: object) -> None:
    bar, _ = _bar(qt_app)

    bar.set_totals(_SHORT_SUMMARY)
    short_width = bar.minimumSizeHint().width()
    bar.set_totals(_LONG_SUMMARY)

    assert bar.total_label.text() == _LONG_TOTAL
    assert bar.minimumSizeHint().width() == short_width


def test_total_sits_right_of_the_combos_and_summary_below(qt_app: object) -> None:
    bar, _ = _bar(qt_app)
    bar.payment_combo.setCurrentIndex(bar.payment_combo.findText("Pix"))
    bar.set_result_count(1, 3, ExpenseFilter(payment_method="Pix"))
    bar.set_totals(TotalsSummary(15_000, (("Pago", 15_000),)))
    bar.show()
    qt_app.processEvents()  # type: ignore[attr-defined]

    combo = bar.payment_combo
    combo_top = combo.mapTo(bar, combo.rect().topLeft()).y()
    combo_bottom = combo.mapTo(bar, combo.rect().bottomLeft()).y()
    total_top = bar.total_label.mapTo(bar, bar.total_label.rect().topLeft()).y()
    total_center = total_top + bar.total_label.height() // 2
    assert combo_top <= total_center <= combo_bottom, (
        f"total center={total_center} is outside the combo row {combo_top}..{combo_bottom}"
    )

    status = bar.status_combo
    status_right = status.mapTo(bar, status.rect().topRight()).x()
    total_left = bar.total_label.mapTo(bar, bar.total_label.rect().topLeft()).x()
    assert total_left >= status_right, (
        f"total left={total_left} overlaps the last combo right edge={status_right}"
    )

    for widget in (bar.summary_label, bar.clear_button):
        top = widget.mapTo(bar, widget.rect().topLeft()).y()
        assert top >= combo_bottom, (
            f"{widget.objectName() or type(widget).__name__} top={top} "
            f"is above combo bottom={combo_bottom}"
        )