"""Pure filter logic for the expenses table (no Qt)."""

from ui.dto import InstallmentRow
from ui.expense_filter import (
    ExpenseFilter,
    FilterOptions,
    TotalsSummary,
    apply_filter,
    empty_message,
    filter_options,
    format_totals,
    is_active,
    summarize_totals,
)


def _row(
    name: str,
    method: str = "Pix",
    category: str = "Mercado",
    debtor: str = "",
    status: str = "Pendente",
) -> InstallmentRow:
    return InstallmentRow(
        name=name,
        installment_label="1/1",
        amount_display="R$ 10,00",
        due_date_display="20/11/2026",
        payment_method_label=method,
        category_label=category,
        status=status,
        debtor_label=debtor,
    )


def _names(rows: list[InstallmentRow]) -> list[str]:
    return [row.name for row in rows]


def test_an_empty_filter_keeps_every_row() -> None:
    rows = [_row("a"), _row("b", method="Nubank")]

    assert apply_filter(rows, ExpenseFilter()) == rows


def test_filters_by_one_field() -> None:
    rows = [_row("a"), _row("b", method="Nubank"), _row("c", method="Nubank")]

    result = apply_filter(rows, ExpenseFilter(payment_method="Nubank"))

    assert _names(result) == ["b", "c"]


def test_two_fields_are_combined_with_and() -> None:
    rows = [
        _row("a", method="Pix", debtor="Ana"),
        _row("b", method="Nubank", debtor="Ana"),
        _row("c", method="Nubank", debtor="Beto"),
    ]

    result = apply_filter(rows, ExpenseFilter(payment_method="Nubank", debtor="Ana"))

    assert _names(result) == ["b"]


def test_all_four_fields_are_combined() -> None:
    rows = [
        _row("a", "Pix", "Mercado", "Ana", "Pago"),
        _row("b", "Pix", "Mercado", "Ana", "Pendente"),
    ]
    wanted = ExpenseFilter("Pix", "Mercado", "Ana", "Pago")

    assert _names(apply_filter(rows, wanted)) == ["a"]


def test_a_filter_with_no_match_returns_nothing() -> None:
    rows = [_row("a")]

    assert apply_filter(rows, ExpenseFilter(status="Vencido")) == []


def test_debtor_dash_and_blank_are_distinct_values() -> None:
    rows = [_row("a", debtor=""), _row("b", debtor="—"), _row("c", debtor="Ana")]

    assert _names(apply_filter(rows, ExpenseFilter(debtor="—"))) == ["b"]
    assert _names(apply_filter(rows, ExpenseFilter(debtor="Ana"))) == ["c"]


def test_options_are_distinct_alphabetical_and_without_blanks() -> None:
    rows = [
        _row("a", method="pix", debtor="", category="Saúde"),
        _row("b", method="Nubank", debtor="Beto", category="Casa"),
        _row("c", method="Nubank", debtor="Ana", status="Pago"),
        _row("d", method="Ágora", debtor="—", category="Casa"),
    ]

    options = filter_options(rows)

    assert options.payment_methods == ("Ágora", "Nubank", "pix")
    assert options.categories == ("Casa", "Mercado", "Saúde")
    assert options.debtors == ("Ana", "Beto", "—")
    assert options.statuses == ("Pago", "Pendente")


def test_options_of_no_rows_are_empty() -> None:
    assert filter_options([]) == FilterOptions((), (), (), ())


def test_is_active_only_when_some_field_is_set() -> None:
    assert is_active(ExpenseFilter()) is False
    assert is_active(ExpenseFilter(status="Pago")) is True


def test_empty_message_names_each_active_field() -> None:
    message = empty_message(ExpenseFilter(payment_method="Nubank", debtor="Ana"))

    assert "Forma de pagamento: Nubank" in message
    assert "Devedor: Ana" in message
    assert "Categoria" not in message
    assert message.startswith("Nenhum gasto")


def _priced(status: str, cents: int) -> InstallmentRow:
    return InstallmentRow(
        name="x",
        installment_label="1/1",
        amount_display="",
        due_date_display="20/11/2026",
        payment_method_label="Pix",
        category_label="Mercado",
        status=status,
        amount_cents=cents,
    )


def test_totals_sum_every_row_and_split_by_status() -> None:
    rows = [_priced("Pago", 10_000), _priced("Pendente", 5_000), _priced("Pago", 2_500)]

    summary = summarize_totals(rows)

    assert summary.total_cents == 17_500
    assert summary.by_status == (("Pendente", 5_000), ("Pago", 12_500))


def test_totals_list_statuses_as_vencido_pendente_pago() -> None:
    rows = [_priced("Pago", 1), _priced("Pendente", 2), _priced("Vencido", 3)]

    statuses = [status for status, _ in summarize_totals(rows).by_status]

    assert statuses == ["Vencido", "Pendente", "Pago"]


def test_totals_leave_out_statuses_without_rows() -> None:
    summary = summarize_totals([_priced("Pago", 700)])

    assert summary.by_status == (("Pago", 700),)


def test_totals_of_no_rows_are_zero() -> None:
    assert summarize_totals([]) == TotalsSummary(0, ())


def test_format_totals_shows_the_breakdown_with_thousands_separator() -> None:
    summary = TotalsSummary(123_456, (("Pendente", 80_000), ("Pago", 43_456)))

    assert format_totals(summary) == (
        "Total: R$ 1.234,56 (Pendente R$ 800,00 · Pago R$ 434,56)"
    )


def test_format_totals_of_no_rows_has_no_breakdown() -> None:
    assert format_totals(TotalsSummary(0, ())) == "Total: R$ 0,00"
