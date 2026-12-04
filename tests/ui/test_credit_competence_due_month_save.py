"""Saving a credit purchase on a card that closes 25 and is due 5.

A purchase on 04/12/2026 belongs to the invoice closing 25/12 and due 05/01/2027,
paid with December's salary, so its competence is 12/2026.
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import InstallmentRepository

from ui.viewmodels.expense_form import ExpenseFormViewModel

from tests.ui.test_expense_form_competence import (
    _card_draft,
    _create_card,
    _seed_person_and_category,
)


def test_save_card_closing_25_due_5_purchase_on_the_4th_is_december(
    session_factory: sessionmaker[Session],
) -> None:
    card = _create_card(session_factory, "25", "5")
    ids = _seed_person_and_category(session_factory)
    draft = _card_draft(card, ids, date(2026, 12, 4))

    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors

    with session_factory() as session:
        row = InstallmentRepository(session).list_by_expense(result.expense_id)[0]
    assert row.due_date == date(2027, 1, 5)
    assert (row.reference_month, row.reference_year) == (12, 2026)
