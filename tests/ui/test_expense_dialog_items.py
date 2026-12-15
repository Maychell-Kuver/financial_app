"""ExpenseDialog with the Simples/Detalhado selector and the items window.

The items window itself is replaced by a named fake (``FakeItemsEditor``) so no
modal opens; its own behaviour is covered by test_items_editor_dialog.py.
"""

from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from core.domain import ExpenseItem
from db.repositories import ExpenseRepository
from tests.ui.edit_support import (  # noqa: F401  (refs is a fixture)
    create_expense,
    installment_ids,
    refs,
)
from tests.ui.item_support import (
    count_all_items,
    items_of,
    sample_items,
    seed_catalog,
)
from tests.ui.rateio_support import seed_rateio_refs
from ui.unit_of_work import unit_of_work
from ui.windows.expense_dialog import ExpenseDialog

SessionFactory = sessionmaker[Session]


class FakeItemsEditor:
    """Stands in for ItemsEditorDialog: records what it was given, returns ``result``."""

    def __init__(self, result: list[ExpenseItem] | None) -> None:
        self.result = result
        self.calls: list[list[ExpenseItem]] = []

    def __call__(self, items: list[ExpenseItem]) -> list[ExpenseItem] | None:
        self.calls.append(list(items))
        return self.result


def _select(combo: object, data: object) -> None:
    index = combo.findData(data)
    assert index >= 0, f"no combo entry for {data}"
    combo.setCurrentIndex(index)


@pytest.fixture
def setup(session_factory: SessionFactory) -> tuple[dict[str, int], dict[str, int]]:
    return seed_rateio_refs(session_factory), seed_catalog(session_factory)


def _open(
    session_factory: SessionFactory,
    ids: dict[str, int],
    editor: FakeItemsEditor,
) -> ExpenseDialog:
    dialog = ExpenseDialog(session_factory=session_factory, items_editor=editor)
    dialog.name_edit.setText("Compra mercado")
    _select(dialog.person_combo, ids["maychell"])
    _select(dialog.category_combo, ids["category"])
    _select(dialog.payment_method_combo, ids["pix"])
    today = date.today()
    dialog.purchase_date_edit.setText(f"15/{today.month:02d}/{today.year}")
    return dialog


def _detailed(dialog: ExpenseDialog) -> None:
    _select(dialog.mode_combo, "detailed")


def _saved_expenses(session_factory: SessionFactory):
    today = date.today()
    with unit_of_work(session_factory) as session:
        return ExpenseRepository(session).list_by_period(today.year, today.month)


def test_the_default_mode_is_simple_and_hides_the_items_button(
    qt_app: object, session_factory: SessionFactory, setup: tuple
) -> None:
    ids, _ = setup
    dialog = _open(session_factory, ids, FakeItemsEditor(None))

    assert dialog.mode_combo.currentData() == "simple"
    assert [dialog.mode_combo.itemText(i) for i in range(2)] == ["Simples", "Detalhado"]
    assert not dialog.items_button.isVisibleTo(dialog)
    assert not dialog.amount_edit.isReadOnly()


def test_detailed_mode_shows_the_items_button_and_locks_the_amount(
    qt_app: object, session_factory: SessionFactory, setup: tuple
) -> None:
    ids, _ = setup
    dialog = _open(session_factory, ids, FakeItemsEditor(None))

    _detailed(dialog)

    assert dialog.items_button.isVisibleTo(dialog)
    assert dialog.items_button.text() == "Adicionar itens"
    assert dialog.amount_edit.isReadOnly()


def test_back_to_simple_unlocks_the_amount_and_hides_the_button(
    qt_app: object, session_factory: SessionFactory, setup: tuple
) -> None:
    ids, _ = setup
    dialog = _open(session_factory, ids, FakeItemsEditor(None))
    _detailed(dialog)

    _select(dialog.mode_combo, "simple")

    assert not dialog.amount_edit.isReadOnly()
    assert not dialog.items_button.isVisibleTo(dialog)


def test_the_items_button_opens_the_editor_and_the_total_becomes_the_amount(
    qt_app: object, session_factory: SessionFactory, setup: tuple
) -> None:
    ids, catalog = setup
    editor = FakeItemsEditor(sample_items(catalog))
    dialog = _open(session_factory, ids, editor)
    _detailed(dialog)

    dialog.items_button.click()

    assert editor.calls == [[]]
    assert dialog.items == sample_items(catalog)
    assert dialog.amount_edit.text() == "60,00"


def test_the_editor_receives_the_items_already_chosen(
    qt_app: object, session_factory: SessionFactory, setup: tuple
) -> None:
    ids, catalog = setup
    editor = FakeItemsEditor(sample_items(catalog))
    dialog = _open(session_factory, ids, editor)
    _detailed(dialog)
    dialog.items_button.click()

    dialog.items_button.click()

    assert editor.calls[1] == sample_items(catalog)


def test_cancelling_the_editor_keeps_the_previous_items(
    qt_app: object, session_factory: SessionFactory, setup: tuple
) -> None:
    ids, catalog = setup
    editor = FakeItemsEditor(sample_items(catalog))
    dialog = _open(session_factory, ids, editor)
    _detailed(dialog)
    dialog.items_button.click()
    editor.result = None

    dialog.items_button.click()

    assert dialog.items == sample_items(catalog)
    assert dialog.amount_edit.text() == "60,00"


def test_saving_in_detailed_mode_persists_the_expense_with_its_items(
    qt_app: object, session_factory: SessionFactory, setup: tuple
) -> None:
    ids, catalog = setup
    dialog = _open(session_factory, ids, FakeItemsEditor(sample_items(catalog)))
    _detailed(dialog)
    dialog.items_button.click()

    dialog.on_accept()

    (saved,) = _saved_expenses(session_factory)
    assert saved.total_amount == 6_000
    assert [i.amount for i in items_of(session_factory, saved.id)] == [2_000, 1_000, 3_000]


def test_saving_in_detailed_mode_without_items_shows_an_error(
    qt_app: object, session_factory: SessionFactory, setup: tuple
) -> None:
    ids, _ = setup
    dialog = _open(session_factory, ids, FakeItemsEditor(None))
    _detailed(dialog)

    dialog.on_accept()

    assert "item" in dialog.error_label.text().lower()
    assert _saved_expenses(session_factory) == []


def test_saving_in_simple_mode_ignores_items_chosen_before_switching_back(
    qt_app: object, session_factory: SessionFactory, setup: tuple
) -> None:
    ids, catalog = setup
    dialog = _open(session_factory, ids, FakeItemsEditor(sample_items(catalog)))
    _detailed(dialog)
    dialog.items_button.click()
    _select(dialog.mode_combo, "simple")
    dialog.amount_edit.setText("50,00")

    dialog.on_accept()

    (saved,) = _saved_expenses(session_factory)
    assert saved.total_amount == 5_000
    assert count_all_items(session_factory) == 0


def test_a_detailed_installment_plan_uses_the_summed_total(
    qt_app: object, session_factory: SessionFactory, setup: tuple
) -> None:
    ids, catalog = setup
    dialog = _open(session_factory, ids, FakeItemsEditor(sample_items(catalog)))
    _select(dialog.payment_method_combo, ids["boleto"])
    dialog.due_date_edit.setText("20/12/2026")
    _detailed(dialog)
    dialog.items_button.click()
    dialog.installments_spin.setValue(3)

    dialog.on_accept()

    (saved,) = _saved_expenses(session_factory)
    assert (saved.total_amount, saved.total_installments) == (6_000, 3)
    assert len(items_of(session_factory, saved.id)) == 3


def test_a_new_dialog_always_opens_in_simple_mode_even_after_a_detailed_save(
    qt_app: object, session_factory: SessionFactory, setup: tuple
) -> None:
    from ui.windows._expense_form_memory import ExpenseFormMemory

    ids, catalog = setup
    memory = ExpenseFormMemory()
    first = ExpenseDialog(
        session_factory=session_factory,
        memory=memory,
        items_editor=FakeItemsEditor(sample_items(catalog)),
    )
    first.name_edit.setText("Compra")
    _select(first.person_combo, ids["maychell"])
    _select(first.category_combo, ids["category"])
    _select(first.payment_method_combo, ids["pix"])
    today = date.today()
    first.purchase_date_edit.setText(f"15/{today.month:02d}/{today.year}")
    _detailed(first)
    first.items_button.click()
    first.on_accept()

    second = ExpenseDialog(session_factory=session_factory, memory=memory)

    assert second.mode_combo.currentData() == "simple"
    assert second.items == []


# --- edit mode ---------------------------------------------------------------


def _detailed_expense(
    session_factory: SessionFactory, refs: dict[str, int]
) -> tuple[int, int, dict[str, int]]:
    from tests.ui.edit_support import edit_draft
    from ui.viewmodels.expense_form import ExpenseFormViewModel

    catalog = seed_catalog(session_factory)
    items = sample_items(catalog)
    draft = edit_draft(refs, "boleto", name="Compra mercado", amount=6_000)
    draft.detailed, draft.items = True, items
    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors
    return result.expense_id, installment_ids(session_factory, result.expense_id)[0], catalog


def test_edit_mode_of_a_detailed_expense_shows_its_items_and_locks_the_mode(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    _, clicked, catalog = _detailed_expense(session_factory, refs)

    dialog = ExpenseDialog(session_factory, installment_id=clicked)

    assert dialog.mode_combo.currentData() == "detailed"
    assert not dialog.mode_combo.isEnabled()
    assert dialog.items_button.isVisibleTo(dialog)
    assert [i.product_id for i in dialog.items] == [
        catalog["meat"], catalog["rice"], catalog["choc"],
    ]
    assert dialog.amount_edit.text() == "60,00"
    assert dialog.amount_edit.isReadOnly()


def test_edit_mode_of_a_simple_expense_stays_simple_and_locked(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")
    clicked = installment_ids(session_factory, expense_id)[0]

    dialog = ExpenseDialog(session_factory, installment_id=clicked)

    assert dialog.mode_combo.currentData() == "simple"
    assert not dialog.mode_combo.isEnabled()
    assert not dialog.items_button.isVisibleTo(dialog)


def test_editing_the_items_of_a_detailed_expense_saves_the_new_items(
    qt_app: object, session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id, clicked, catalog = _detailed_expense(session_factory, refs)
    new_items = sample_items(catalog)[:1]
    editor = FakeItemsEditor(new_items)
    dialog = ExpenseDialog(
        session_factory,
        installment_id=clicked,
        items_editor=editor,
        confirm_all=lambda total: True,
        ask_scope=lambda: "only_this",
        notify_skipped=lambda numbers: None,
    )

    dialog.items_button.click()
    dialog.on_accept()

    # The editor gets the stored items (with their database ids), in order.
    (given,) = editor.calls
    assert [(i.product_id, i.quantity_base, i.amount) for i in given] == [
        (i.product_id, i.quantity_base, i.amount) for i in sample_items(catalog)
    ]
    stored = items_of(session_factory, expense_id)
    assert [(i.product_id, i.amount) for i in stored] == [(catalog["meat"], 2_000)]
    with unit_of_work(session_factory) as session:
        assert ExpenseRepository(session).get(expense_id).total_amount == 2_000
