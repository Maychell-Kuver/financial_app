"""Pure filter logic for the expenses table (no Qt)."""

from ui.dto import InstallmentRow
from ui.expense_filter import (
    ExpenseFilter,
    FilterOptions,
    apply_filter,
    empty_message,
    filter_options,
    is_active,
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
