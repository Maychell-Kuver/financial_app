"""Bug condition exploration: credit card competence flow through the ui layer.

Property 1 of credit-card-competence-month-fix. On unfixed code these tests
fail: ``CardRef`` has no ``closing_day``, the form hardcodes closing_day=1 and
ignores the purchase date, and the listing groups by due month.

Real repositories against a migrated temp database; no mocks.
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import CategoryRepository, PersonRepository

from ui.dto import CardFormValues, CardRef, ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.card_management import CardManagementViewModel
from ui.viewmodels.expense_form import ExpenseFormViewModel
from ui.viewmodels.expense_list import InstallmentListViewModel, RefLookup
from ui.viewmodels.references import ReferenceDataViewModel


def _create_card(
    session_factory: sessionmaker[Session], closing_day: str, due_day: str
) -> CardRef:
    """Create a card through the viewmodel and read it back as a CardRef."""
    result = CardManagementViewModel(session_factory).create(
        CardFormValues("Roxinho", "Nubank", closing_day, due_day)
    )
    assert result.ok, result.messages
    with unit_of_work(session_factory) as session:
        cards = ReferenceDataViewModel(session).cards()
    return next(card for card in cards if card.id == result.card_id)


def _seed_person_and_category(session_factory: sessionmaker[Session]) -> tuple[int, int]:
    with unit_of_work(session_factory) as session:
        person_id = PersonRepository(session).add(name="Alice")
        category_id = CategoryRepository(session).add(
            name="Mercado", requires_debtor=False
        )
    return person_id, category_id


def _credit_draft(
    card: CardRef, ids: tuple[int, int], purchase: date, installments: int = 1
) -> ExpenseDraft:
    return ExpenseDraft(
        name="Compra no cartão",
        total_amount=10_000,
        ref_month=purchase.month,
        ref_year=purchase.year,
        person_id=ids[0],
        category_id=ids[1],
        payment_method_id=card.payment_method_id,
        payment_method_type="card",
        total_installments=installments,
        purchase_date=purchase,
        user_due_date=None,
        modality="credit",
        debtor_id=None,
        split=False,
        split_debtor_ids=[],
        card=card,
    )


def test_card_ref_carries_the_real_closing_day(
    session_factory: sessionmaker[Session],
) -> None:
    card = _create_card(session_factory, closing_day="3", due_day="11")

    assert card.closing_day == 3
    assert card.due_day == 11


def test_preview_before_closing_uses_the_purchase_month_invoice(
    session_factory: sessionmaker[Session],
) -> None:
    card = _create_card(session_factory, "3", "11")
    ids = _seed_person_and_category(session_factory)
    draft = _credit_draft(card, ids, date(2026, 11, 1))

    preview = ExpenseFormViewModel().build_preview(draft, card)

    line = preview.lines[0]
    assert line.due_date == date(2026, 11, 11)
    # Purchase on day 1 <= closing_day 3 belongs to the previous invoice competence.
    assert (line.reference_month, line.reference_year) == (10, 2026)


def test_purchase_on_10_nov_is_listed_in_november_due_in_december(
    session_factory: sessionmaker[Session],
) -> None:
    card = _create_card(session_factory, "3", "11")
    ids = _seed_person_and_category(session_factory)
    draft = _credit_draft(card, ids, date(2026, 11, 10))

    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors

    refs = RefLookup(payment_methods={}, categories={})
    with unit_of_work(session_factory) as session:
        view_model = InstallmentListViewModel(session, refs)
        november = view_model.rows_for_period(2026, 11, today=date(2026, 11, 20))
        december = view_model.rows_for_period(2026, 12, today=date(2026, 11, 20))

    assert [row.due_date_display for row in november] == ["11/12/2026"]
    assert december == []


def test_purchase_on_2_nov_is_listed_in_october_due_in_november(
    session_factory: sessionmaker[Session],
) -> None:
    card = _create_card(session_factory, "3", "11")
    ids = _seed_person_and_category(session_factory)
    draft = _credit_draft(card, ids, date(2026, 11, 2))

    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors

    refs = RefLookup(payment_methods={}, categories={})
    with unit_of_work(session_factory) as session:
        view_model = InstallmentListViewModel(session, refs)
        october = view_model.rows_for_period(2026, 10, today=date(2026, 11, 20))
        november = view_model.rows_for_period(2026, 11, today=date(2026, 11, 20))

    assert [row.due_date_display for row in october] == ["11/11/2026"]
    assert november == []
