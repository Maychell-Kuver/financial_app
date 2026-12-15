"""Expense dates (purchase and due) must be in 2020 or later.

Uses the named fake widgets of ``test_value_type_conversion`` so no Qt dialog
is needed; ``draft_from_dialog`` raises the ValueError the dialog shows.
"""

import pytest

from tests.ui.test_value_type_conversion import FakeText, build, make_dialog


@pytest.mark.parametrize("field", ["purchase_date_edit", "due_date_edit"])
@pytest.mark.parametrize("text", ["31/12/2019", "01/01/1900", "15/12/0206"])
def test_a_date_before_2020_is_rejected_naming_the_value(field: str, text: str) -> None:
    dialog = make_dialog(1_000, 1, "total")
    setattr(dialog, field, FakeText(text))

    with pytest.raises(ValueError) as exc:
        build(dialog)

    message = str(exc.value)
    assert text in message
    assert "2020" in message


@pytest.mark.parametrize("text", ["01/01/2020", "15/12/2026", "31/12/2099"])
def test_a_date_from_2020_on_is_accepted(text: str) -> None:
    dialog = make_dialog(1_000, 1, "total")
    dialog.purchase_date_edit = FakeText(text)

    draft = build(dialog)

    assert draft.purchase_date is not None
    assert draft.purchase_date.year >= 2020


def test_a_blank_due_date_is_still_allowed() -> None:
    dialog = make_dialog(1_000, 1, "total")
    dialog.due_date_edit = FakeText("")

    assert build(dialog).user_due_date is None
