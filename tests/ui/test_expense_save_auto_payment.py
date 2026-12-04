"""Saving an expense registers the Payment for immediate-payment methods.

RED phase: ``_persist_installments`` writes no Payment yet, so every saved
installment is still pending.
"""

from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PaymentRepository,
)

from tests.ui.card_support import ensure_support_refs, reset_card_tables, seed_card
from tests.ui.person_support import seed_person
from ui.dto import CardRef, ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel

PURCHASE = date(2026, 11, 10)

# (installment number, paid amount, payment date) per saved installment.
PaidRow = tuple[int, int, str | None]


@pytest.fixture
def refs(session_factory: sessionmaker[Session]) -> dict[str, int]:
    reset_card_tables(session_factory)
    person_id, category_id = ensure_support_refs(session_factory)
    ids: dict[str, int] = {"person_id": person_id, "category_id": category_id}
    with unit_of_work(session_factory) as session:
        repo = PaymentMethodRepository(session)
        for name, kind in (("Pix", "pix"), ("Dinheiro", "cash"), ("Boleto", "boleto")):
            ids[kind] = repo.add(name=name, type=kind)
    return ids


def _draft(
    refs: dict[str, int],
    method: str,
    *,
    modality: str | None = None,
    installments: int = 1,
    purchase_date: date | None = PURCHASE,
    current: int = 1,
    total: int = 9_000,
    method_id: int | None = None,
    card: CardRef | None = None,
) -> ExpenseDraft:
    return ExpenseDraft(
        name="Compra",
        total_amount=total,
        ref_month=11,
        ref_year=2026,
        person_id=refs["person_id"],
        category_id=refs["category_id"],
        payment_method_id=method_id if method_id is not None else refs[method],
        payment_method_type=method,
        total_installments=installments,
        purchase_date=purchase_date,
        user_due_date=date(2026, 11, 20) if purchase_date is None else None,
        modality=modality,  # type: ignore[arg-type]
        debtor_id=None,
        split=False,
        split_debtor_ids=[],
        card=card,
        current_installment=current,
    )


def _paid_rows(session_factory: sessionmaker[Session], expense_id: int) -> list[PaidRow]:
    """Return (number, total paid, payment date) for every installment."""
    with unit_of_work(session_factory) as session:
        payments = PaymentRepository(session)
        rows: list[PaidRow] = []
        for inst in InstallmentRepository(session).list_by_expense(expense_id):
            found = payments.list_by_installment(inst.id)
            rows.append((inst.number, sum(p.amount for p in found), _date_of(found)))
        return rows


def _date_of(found: list) -> str | None:
    return found[0].date.isoformat() if found else None


def _save(session_factory: sessionmaker[Session], draft: ExpenseDraft) -> int:
    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors
    assert result.expense_id is not None
    return result.expense_id


@pytest.mark.parametrize("method", ["cash", "pix"])
def test_cash_and_pix_are_saved_as_paid(
    session_factory: sessionmaker[Session], refs: dict[str, int], method: str
) -> None:
    expense_id = _save(session_factory, _draft(refs, method))

    assert _paid_rows(session_factory, expense_id) == [(1, 9_000, "2026-11-10")]


def test_payment_date_falls_back_to_the_installment_due_date(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    expense_id = _save(session_factory, _draft(refs, "pix", purchase_date=None))

    assert _paid_rows(session_factory, expense_id) == [(1, 9_000, "2026-11-20")]


def test_pix_installments_pay_only_the_reference_month(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    expense_id = _save(session_factory, _draft(refs, "pix", installments=3))

    assert _paid_rows(session_factory, expense_id) == [
        (1, 3_000, "2026-11-10"),
        (2, 0, None),
        (3, 0, None),
    ]


def test_pix_started_mid_plan_follows_the_reference_month_rule(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    # Contract change: the purchase date (Nov) belongs to installment 2, so the
    # plan is 1/3 (Oct, stored as paid history), 2/3 (Nov, the reference month,
    # so the pix rule pays it) and 3/3 (Dec, pending).
    draft = _draft(refs, "pix", installments=3, current=2)
    expense_id = _save(session_factory, draft)

    assert _paid_rows(session_factory, expense_id) == [
        (1, 3_000, "2026-11-10"),
        (2, 3_000, "2026-11-10"),
        (3, 0, None),
    ]


def test_boleto_stays_pending(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    draft = _draft(refs, "boleto", purchase_date=None)

    assert _paid_rows(session_factory, _save(session_factory, draft)) == [(1, 0, None)]


def _card_draft(
    session_factory: sessionmaker[Session], refs: dict[str, int], modality: str
) -> ExpenseDraft:
    card = seed_card(session_factory, f"Cartao-{modality}")
    ref = CardRef(
        id=card.id,
        payment_method_id=card.payment_method_id,
        nickname=card.nickname,
        closing_day=card.closing_day,
        due_day=card.due_day,
    )
    return _draft(
        refs, "card", modality=modality, method_id=card.payment_method_id, card=ref
    )


def test_debit_card_is_saved_as_paid(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    draft = _card_draft(session_factory, refs, "debit")

    assert _paid_rows(session_factory, _save(session_factory, draft)) == [
        (1, 9_000, "2026-11-10")
    ]


def test_credit_card_stays_pending(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    draft = _card_draft(session_factory, refs, "credit")

    assert _paid_rows(session_factory, _save(session_factory, draft)) == [(1, 0, None)]


def test_split_pix_pays_each_part_with_its_own_amount(
    session_factory: sessionmaker[Session], refs: dict[str, int]
) -> None:
    debtor = seed_person(session_factory, "Bob", type="debtor")
    draft = _draft(refs, "pix", total=10_000)
    draft.split, draft.split_debtor_ids = True, [debtor]

    _save(session_factory, draft)

    with unit_of_work(session_factory) as session:
        parts = ExpenseRepository(session).list_by_period(2026, 11)
    paid = sorted(sum(r[1] for r in _paid_rows(session_factory, p.id)) for p in parts)
    assert paid == [5_000, 5_000]
