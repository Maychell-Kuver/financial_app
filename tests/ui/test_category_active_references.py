"""Inactive categories: kept in lookups, hidden from the new-expense combo (RED).

``CategoryRef`` gains ``active`` (default True so existing constructors keep
working). ``ReferenceDataViewModel.categories()`` still returns every category
(old expenses and reports need the label); ``ExpenseDialog`` only offers the
active ones.
"""

import os

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import CategoryRepository
from ui.dto import CategoryRef
from ui.unit_of_work import unit_of_work
from ui.viewmodels.references import ReferenceDataViewModel
from ui.windows.expense_dialog import ExpenseDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_category_ref_is_active_by_default() -> None:
    assert CategoryRef(id=1, name="X", requires_debtor=False).active is True


def test_categories_returns_inactive_ones_flagged(session: Session) -> None:
    repo = CategoryRepository(session)
    pets = repo.create("Pets")
    repo.set_active(pets, False)
    market = repo.add(name="Mercado", requires_debtor=False)

    refs = ReferenceDataViewModel(session).categories()

    assert refs == [
        CategoryRef(id=pets, name="Pets", requires_debtor=False, active=False),
        CategoryRef(id=market, name="Mercado", requires_debtor=False, active=True),
    ]


def test_expense_dialog_combo_lists_only_active_categories(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    with unit_of_work(session_factory) as session:
        repo = CategoryRepository(session)
        repo.set_active(repo.create("Pets"), False)
        repo.create("Casa")

    dialog = ExpenseDialog(session_factory=session_factory)

    names = [
        dialog.category_combo.itemText(i) for i in range(dialog.category_combo.count())
    ]
    assert names == ["Casa"]
