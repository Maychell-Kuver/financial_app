"""Compact preview: long plans show a paid summary, 6 pending lines, '...' and the last."""

from tests.ui.test_render_preview import _line, _preview
from ui.viewmodels.expense_form import render_preview_text


def _rows(total: int, paid: int) -> list[str]:
    lines = tuple(_line(i + 1, i < paid) for i in range(total))
    return render_preview_text(_preview(lines)).split("\n")


def test_forty_eight_with_three_paid_matches_the_agreed_layout() -> None:
    rows = _rows(48, 3)

    assert len(rows) == 10
    assert rows[0] == "RESUMO"
    assert rows[1] == "✓ 3 parcelas pagas"
    assert [r.split(" ")[0] for r in rows[2:8]] == [f"{n}/48" for n in range(4, 10)]
    assert rows[8] == "..."
    assert rows[9].startswith("48/48")


def test_single_paid_installment_uses_the_singular() -> None:
    assert _rows(10, 1)[1] == "✓ 1 parcela paga"


def test_no_paid_line_when_nothing_is_paid() -> None:
    rows = _rows(10, 0)

    assert not any("paga" in row for row in rows)
    assert [r.split(" ")[0] for r in rows[1:7]] == [f"{n}/10" for n in range(1, 7)]
    assert rows[7] == "..."
    assert rows[8].startswith("10/10")


def test_seven_or_fewer_lines_keep_the_full_render() -> None:
    rows = _rows(7, 3)

    assert len(rows) == 8
    assert all(row.startswith("✓") for row in rows[1:4])
    assert not any(row == "..." for row in rows)


def test_no_ellipsis_when_every_pending_line_fits() -> None:
    rows = _rows(10, 3)

    assert rows[1] == "✓ 3 parcelas pagas"
    assert [r.split(" ")[0] for r in rows[2:]] == [f"{n}/10" for n in range(4, 11)]
