"""Tests for the pure render_preview_text (multi-line preview, no Qt)."""

from datetime import date

from hypothesis import given, settings
from hypothesis import strategies as st

from ui.dto import InstallmentPreview, InstallmentPreviewLine
from ui.formatting import centavos_to_reais_str, date_to_br
from ui.viewmodels.expense_form import render_preview_text


def _line(number: int, existing: bool = False) -> InstallmentPreviewLine:
    return InstallmentPreviewLine(
        number=number,
        amount_centavos=8334,
        due_date=date(2026, 10, 10),
        is_existing=existing,
    )


def _preview(lines: tuple[InstallmentPreviewLine, ...]) -> InstallmentPreview:
    return InstallmentPreview(valid=True, lines=lines, summary="RESUMO")


def test_valid_preview_has_summary_plus_one_line_per_installment() -> None:
    text = render_preview_text(_preview((_line(1), _line(2), _line(3))))
    rows = text.split("\n")
    assert len(rows) == 4
    assert rows[0] == "RESUMO"


def test_existing_line_has_check_and_paid_suffix() -> None:
    text = render_preview_text(_preview((_line(1, True), _line(2))))
    expected = f"✓ 1/2 — {centavos_to_reais_str(8334)} — {date_to_br(date(2026, 10, 10))} (paga)"
    assert text.split("\n")[1] == expected


def test_new_line_has_no_markers() -> None:
    text = render_preview_text(_preview((_line(1, True), _line(2))))
    row = text.split("\n")[2]
    assert row == f"2/2 — {centavos_to_reais_str(8334)} — {date_to_br(date(2026, 10, 10))}"
    assert "✓" not in row and "(paga)" not in row


def test_invalid_preview_returns_only_reason() -> None:
    invalid = InstallmentPreview(valid=False, lines=(), summary="Motivo X")
    assert render_preview_text(invalid) == "Motivo X"


# Feature: installment-value-mode, Property 9: Renderização tem uma linha por parcela mais o resumo
# Feature: installment-value-mode, Property 10: Parcelas existentes recebem "✓" e "(paga)"
# **Validates: Requirements 6.1, 6.2, 6.3**
@settings(max_examples=100)
# Contract change: plans longer than 7 lines are compacted (see
# test_render_preview_compact.py), so the one-row-per-line property now covers
# the full-render range 1..7 only.
@given(flags=st.lists(st.booleans(), min_size=1, max_size=7))
def test_render_lines_and_markers_property(flags: list[bool]) -> None:
    lines = tuple(_line(i + 1, f) for i, f in enumerate(flags))
    rows = render_preview_text(_preview(lines)).split("\n")
    assert len(rows) == len(lines) + 1
    assert rows[0] == "RESUMO"
    for row, line in zip(rows[1:], lines):
        assert ("✓" in row) == line.is_existing
        assert ("(paga)" in row) == line.is_existing
