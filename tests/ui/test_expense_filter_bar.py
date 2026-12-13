"""ExpenseFilterBar: four combos, a result summary and the clear link."""

import pytest
from PySide6.QtCore import Qt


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
    bar.set_totals(TotalsSummary(15_000, (("Pago", 15_000),)))
    assert bar.summary_label.text() == "5 de 23 gastos - R$ 150,00 (R$ 150,00 pagos)"


def test_summary_is_the_same_when_totals_arrive_before_the_count(
    qt_app: object,
) -> None:
    bar, _ = _bar(qt_app)
    bar.set_totals(TotalsSummary(100_000, (("Pendente", 50_000), ("Pago", 50_000))))
    bar.set_result_count(50, 50, ExpenseFilter())
    assert bar.summary_label.text() == (
        "50 de 50 gastos - R$ 1.000,00 (R$ 500,00 pendentes e R$ 500,00 pagos)"
    )

def test_summary_explains_when_nothing_matches(qt_app: object) -> None:
    bar, _ = _bar(qt_app)

    bar.set_result_count(0, 7, ExpenseFilter(debtor="Zeca"))

    assert "Nenhum gasto" in bar.summary_label.text()
    assert "Devedor: Zeca" in bar.summary_label.text()
    assert bar.clear_button.isHidden() is False


def test_zero_rows_without_a_filter_is_not_a_filter_message(qt_app: object) -> None:
    bar, _ = _bar(qt_app)
    bar.set_result_count(0, 0, ExpenseFilter())
    bar.set_totals(TotalsSummary(0, ()))
    assert bar.summary_label.text() == "0 de 0 gastos - R$ 0,00"


def test_set_totals_keeps_the_count_in_the_summary(qt_app: object) -> None:
    bar, _ = _bar(qt_app)
    bar.set_result_count(5, 23, ExpenseFilter(status="Pago"))
    bar.set_totals(TotalsSummary(0, ()))
    assert bar.summary_label.text() == "5 de 23 gastos - R$ 0,00"

# 99_999_999 centavos = R$ 999.999,99 in each status: the widest text the bar can show.
_LONG_SUMMARY = TotalsSummary(
    299_999_997,
    (("Vencido", 99_999_999), ("Pendente", 99_999_999), ("Pago", 99_999_999)),
)
_LONG_TOTAL = format_totals(_LONG_SUMMARY)
_SHORT_SUMMARY = TotalsSummary(0, ())


def test_a_long_total_does_not_widen_the_bar(qt_app: object) -> None:
    bar, _ = _bar(qt_app)
    bar.set_result_count(50, 50, ExpenseFilter())
    bar.set_totals(_SHORT_SUMMARY)
    short_width = bar.minimumSizeHint().width()
    bar.set_totals(_LONG_SUMMARY)
    assert bar.summary_label.text() == f"50 de 50 gastos - {_LONG_TOTAL}"
    assert bar.minimumSizeHint().width() == short_width


def _shown_bar_with_filter(qt_app: object) -> ExpenseFilterBar:
    bar, _ = _bar(qt_app)
    bar.payment_combo.setCurrentIndex(bar.payment_combo.findText("Pix"))
    bar.set_result_count(1, 3, ExpenseFilter(payment_method="Pix"))
    bar.set_totals(TotalsSummary(15_000, (("Pago", 15_000),)))
    bar.resize(1000, bar.sizeHint().height())
    bar.show()
    qt_app.processEvents()  # type: ignore[attr-defined]
    return bar


def _top(bar: ExpenseFilterBar, widget: object) -> int:
    return widget.mapTo(bar, widget.rect().topLeft()).y()  # type: ignore[attr-defined]


def test_total_label_is_gone_from_the_combo_row(qt_app: object) -> None:
    bar = _shown_bar_with_filter(qt_app)
    total_label = getattr(bar, "total_label", None)
    assert total_label is None or not total_label.isVisible()


def test_summary_is_one_left_aligned_line_on_the_second_row(qt_app: object) -> None:
    bar = _shown_bar_with_filter(qt_app)
    combo_bottom = bar.payment_combo.mapTo(bar, bar.payment_combo.rect().bottomLeft()).y()
    label = bar.summary_label
    assert _top(bar, label) >= combo_bottom
    assert label.mapTo(bar, label.rect().topLeft()).x() <= 30
    assert label.alignment() & Qt.AlignmentFlag.AlignLeft
    assert not label.wordWrap()  # one line, never wrapped


def test_clear_link_is_at_the_right_end_of_the_second_row(qt_app: object) -> None:
    bar = _shown_bar_with_filter(qt_app)
    button, label = bar.clear_button, bar.summary_label
    assert button.isVisible()
    assert _top(bar, button) == pytest.approx(_top(bar, label), abs=label.height())
    right = button.mapTo(bar, button.rect().topRight()).x()
    assert bar.width() - right <= 30, f"clear right={right}, bar width={bar.width()}"
    label_right = label.mapTo(bar, label.rect().topRight()).x()
    assert label_right <= button.mapTo(bar, button.rect().topLeft()).x()


def test_clear_link_is_not_shown_without_a_filter(qt_app: object) -> None:
    bar, _ = _bar(qt_app)
    bar.set_result_count(3, 3, ExpenseFilter())
    bar.show()
    qt_app.processEvents()  # type: ignore[attr-defined]
    assert not bar.clear_button.isVisible()
