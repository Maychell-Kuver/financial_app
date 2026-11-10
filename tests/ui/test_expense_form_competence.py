"""Expense form preview/save with the credit card competence month.

Task 4.7 of credit-card-competence-month-fix (RED first). On unfixed code the
form hardcodes closing_day=1, ignores the purchase date for credit and never
fills ``reference_month``/``reference_year`` on preview lines or saved rows.

Real repositories against a migrated temp database; no mocks.
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    CategoryRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.dto import CardFormValues, CardRef, ExpenseDraft, InstallmentPreviewLine
from ui.unit_of_work import unit_of_work
from ui.viewmodels.card_management import CardManagementViewModel
from ui.viewmodels.expense_form import ExpenseFormViewModel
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


def _card_draft(
    card: CardRef | None,
    ids: tuple[int, int],
    purchase: date,
    installments: int = 1,
    modality: str = "credit",
    payment_method_id: int | None = None,
) -> ExpenseDraft:
    return ExpenseDraft(
        name="Compra no cartão",
        total_amount=30_000,
        ref_month=purchase.month,
        ref_year=purchase.year,
        person_id=ids[0],
        category_id=ids[1],
        payment_method_id=payment_method_id or (card.payment_method_id if card else 0),
        payment_method_type="card",
        total_installments=installments,
        purchase_date=purchase,
        user_due_date=None,
        modality=modality,
        debtor_id=None,
        split=False,
        split_debtor_ids=[],
        card=card,
    )


def _saved(session_factory: sessionmaker[Session], expense_id: int | None) -> list:
    with unit_of_work(session_factory) as session:
        return list(InstallmentRepository(session).list_by_expense(expense_id))


def test_preview_line_competence_fields_default_to_none() -> None:
    line = InstallmentPreviewLine(
        number=1, amount_centavos=100, due_date=date(2026, 1, 1), is_existing=False
    )

    assert line.reference_month is None
    assert line.reference_year is None


def test_credit_preview_uses_real_closing_day_for_due_date_and_competence(
    session_factory: sessionmaker[Session],
) -> None:
    """closing 25 / due 5, purchase 10/11/2026, 3x: due base is December."""
    card = _create_card(session_factory, "25", "5")
    ids = _seed_person_and_category(session_factory)
    draft = _card_draft(card, ids, date(2026, 11, 10), installments=3)

    preview = ExpenseFormViewModel().build_preview(draft, card)

    assert [line.due_date for line in preview.lines] == [
        date(2026, 12, 5),
        date(2027, 1, 5),
        date(2027, 2, 5),
    ]
    assert [(l.reference_month, l.reference_year) for l in preview.lines] == [
        (10, 2026),
        (11, 2026),
        (12, 2026),
    ]


def test_credit_preview_after_closing_moves_to_next_invoice(
    session_factory: sessionmaker[Session],
) -> None:
    """closing 3 / due 11, purchase 10/11/2026: closes in December, due 11/12."""
    card = _create_card(session_factory, "3", "11")
    ids = _seed_person_and_category(session_factory)
    draft = _card_draft(card, ids, date(2026, 11, 10))

    line = ExpenseFormViewModel().build_preview(draft, card).lines[0]

    assert line.due_date == date(2026, 12, 11)
    assert (line.reference_month, line.reference_year) == (11, 2026)


def test_credit_without_purchase_date_falls_back_to_first_of_ref_month(
    session_factory: sessionmaker[Session],
) -> None:
    card = _create_card(session_factory, "3", "11")
    ids = _seed_person_and_category(session_factory)
    draft = _card_draft(card, ids, date(2026, 11, 20))
    draft.purchase_date = None  # ref 11/2026 -> competence = ref month (11/2026)

    line = ExpenseFormViewModel().build_preview(draft, card).lines[0]

    assert line.due_date == date(2026, 12, 11)
    assert (line.reference_month, line.reference_year) == (11, 2026)


def test_credit_save_persists_competence_and_due_dates(
    session_factory: sessionmaker[Session],
) -> None:
    card = _create_card(session_factory, "25", "5")
    ids = _seed_person_and_category(session_factory)
    draft = _card_draft(card, ids, date(2026, 11, 10), installments=3)

    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors

    rows = sorted(_saved(session_factory, result.expense_id), key=lambda i: i.number)
    assert [r.due_date for r in rows] == [
        date(2026, 12, 5),
        date(2027, 1, 5),
        date(2027, 2, 5),
    ]
    assert [(r.reference_month, r.reference_year) for r in rows] == [
        (10, 2026),
        (11, 2026),
        (12, 2026),
    ]


def test_credit_without_card_keeps_current_fallback_path(
    session_factory: sessionmaker[Session],
) -> None:
    """card=None on a credit draft: due date comes from the purchase date."""
    ids = _seed_person_and_category(session_factory)
    draft = _card_draft(None, ids, date(2026, 11, 10), installments=2)

    preview = ExpenseFormViewModel().build_preview(draft, None)

    assert preview.valid is True
    assert [line.due_date for line in preview.lines] == [
        date(2026, 11, 10),
        date(2026, 12, 10),
    ]
    assert [(l.reference_month, l.reference_year) for l in preview.lines] == [
        (11, 2026),
        (12, 2026),
    ]


def test_non_credit_save_persists_competence_equal_to_due_month(
    session_factory: sessionmaker[Session],
) -> None:
    ids = _seed_person_and_category(session_factory)
    with unit_of_work(session_factory) as session:
        pix_id = PaymentMethodRepository(session).add(name="Pix", type="pix")
    draft = _card_draft(None, ids, date(2026, 11, 28), 3, None, pix_id)  # type: ignore[arg-type]
    draft.payment_method_type = "pix"

    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors

    rows = sorted(_saved(session_factory, result.expense_id), key=lambda i: i.number)
    assert [r.due_date for r in rows] == [
        date(2026, 11, 28),
        date(2026, 12, 28),
        date(2027, 1, 28),
    ]
    assert [(r.reference_month, r.reference_year) for r in rows] == [
        (r.due_date.month, r.due_date.year) for r in rows
    ]
    assert rows[0].reference_month == 11


def test_card_debit_save_persists_competence_equal_to_due_month(
    session_factory: sessionmaker[Session],
) -> None:
    card = _create_card(session_factory, "3", "11")
    ids = _seed_person_and_category(session_factory)
    draft = _card_draft(card, ids, date(2026, 11, 10), modality="debit")

    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors

    row = _saved(session_factory, result.expense_id)[0]
    assert row.due_date == date(2026, 11, 10)
    assert (row.reference_month, row.reference_year) == (11, 2026)
