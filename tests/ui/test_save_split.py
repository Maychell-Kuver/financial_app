"""Integration tests for ExpenseFormViewModel.save (split path).

A split draft fans a single expense out into N+1 sibling expenses — one owner
part (debtor_id=None) plus one part per selected debtor — all sharing a single
generated ``group_id`` (Requirement 7.3). The parts' ``total_amount`` values
sum back to the original total, with the remainder centavos landing on the
owner (Requirement 7.4). Everything is written inside one unit of work so the
siblings and their installments commit together (Requirement 6.4).

These tests exercise the real repositories against a migrated temp database
(fixture ``session_factory``), seeding the FK prerequisites — person, category,
payment_method and the debtor people — through the existing repositories first.
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from tests.ui.person_support import seed_person

from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel


def _seed_split_prerequisites(
    session_factory: sessionmaker[Session],
) -> tuple[int, int, int, list[int]]:
    """Seed person / category / payment_method / two debtor people.

    Returns (person_id, category_id, payment_method_id, [debtor1, debtor2]).
    Seeding runs in its own committed unit of work so the rows exist before the
    draft is saved.
    """
    with unit_of_work(session_factory) as session:
        person_repo = PersonRepository(session)
        owner_id = person_repo.add(name="Alice")
        category_id = CategoryRepository(session).add(
            name="Viagem", requires_debtor=True
        )
        payment_method_id = PaymentMethodRepository(session).add(name="Pix", type="pix")
    # Split debtors must be active DEBTOR people (person-registration Req 7.7).
    debtor1 = seed_person(session_factory, "Bob", type="debtor")
    debtor2 = seed_person(session_factory, "Carol", type="debtor")
    return owner_id, category_id, payment_method_id, [debtor1, debtor2]


def _split_pix_draft(
    person_id: int,
    category_id: int,
    payment_method_id: int,
    debtor_ids: list[int],
) -> ExpenseDraft:
    """Build a valid split pix draft: 2 debtors, 1 installment, remainder on owner.

    total_amount=10_000 across 3 siblings → owner 3334, each debtor 3333.
    """
    return ExpenseDraft(
        name="Airbnb Chalé",
        total_amount=10_000,
        ref_month=9,
        ref_year=2026,
        person_id=person_id,
        category_id=category_id,
        payment_method_id=payment_method_id,
        payment_method_type="pix",
        total_installments=1,
        purchase_date=date(2026, 9, 15),
        user_due_date=None,
        modality=None,
        debtor_id=None,
        split=True,
        split_debtor_ids=debtor_ids,
        card=None,
    )


def test_split_persists_n_plus_one_siblings_same_group(
    session_factory: sessionmaker[Session],
) -> None:
    """A 2-debtor split persists 3 siblings sharing one non-None group_id."""
    person_id, category_id, pm_id, debtor_ids = _seed_split_prerequisites(
        session_factory
    )
    draft = _split_pix_draft(person_id, category_id, pm_id, debtor_ids)

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert result.ok is True
    assert result.expense_id is not None

    with unit_of_work(session_factory) as session:
        siblings = ExpenseRepository(session).list_by_period(2026, 9)

    assert len(siblings) == 3
    group_ids = {sib.group_id for sib in siblings}
    assert len(group_ids) == 1
    assert None not in group_ids


def test_split_owner_part_is_the_returned_expense(
    session_factory: sessionmaker[Session],
) -> None:
    """The owner part (debtor_id=None) is the expense id returned on success."""
    person_id, category_id, pm_id, debtor_ids = _seed_split_prerequisites(
        session_factory
    )
    draft = _split_pix_draft(person_id, category_id, pm_id, debtor_ids)

    result = ExpenseFormViewModel(session_factory).save(draft)

    with unit_of_work(session_factory) as session:
        siblings = ExpenseRepository(session).list_by_period(2026, 9)

    owners = [sib for sib in siblings if sib.debtor_id is None]
    assert len(owners) == 1
    assert owners[0].id == result.expense_id


def test_split_debtor_parts_carry_the_selected_debtor_ids(
    session_factory: sessionmaker[Session],
) -> None:
    """Each debtor part carries one of the selected debtor ids, none repeated."""
    person_id, category_id, pm_id, debtor_ids = _seed_split_prerequisites(
        session_factory
    )
    draft = _split_pix_draft(person_id, category_id, pm_id, debtor_ids)

    ExpenseFormViewModel(session_factory).save(draft)

    with unit_of_work(session_factory) as session:
        siblings = ExpenseRepository(session).list_by_period(2026, 9)

    debtor_parts = sorted(
        sib.debtor_id for sib in siblings if sib.debtor_id is not None
    )
    assert debtor_parts == sorted(debtor_ids)


def test_split_totals_sum_to_the_original_with_remainder_on_owner(
    session_factory: sessionmaker[Session],
) -> None:
    """Sibling totals sum to the original; remainder lands on the owner part."""
    person_id, category_id, pm_id, debtor_ids = _seed_split_prerequisites(
        session_factory
    )
    draft = _split_pix_draft(person_id, category_id, pm_id, debtor_ids)

    ExpenseFormViewModel(session_factory).save(draft)

    with unit_of_work(session_factory) as session:
        siblings = ExpenseRepository(session).list_by_period(2026, 9)

    assert sum(sib.total_amount for sib in siblings) == 10_000
    owner = next(sib for sib in siblings if sib.debtor_id is None)
    debtor_totals = [sib.total_amount for sib in siblings if sib.debtor_id is not None]
    assert owner.total_amount == 3334
    assert debtor_totals == [3333, 3333]


def test_split_each_sibling_has_its_own_installments(
    session_factory: sessionmaker[Session],
) -> None:
    """Each sibling persists N installments whose amounts sum to its own total."""
    person_id, category_id, pm_id, debtor_ids = _seed_split_prerequisites(
        session_factory
    )
    draft = _split_pix_draft(person_id, category_id, pm_id, debtor_ids)

    ExpenseFormViewModel(session_factory).save(draft)

    with unit_of_work(session_factory) as session:
        expense_repo = ExpenseRepository(session)
        inst_repo = InstallmentRepository(session)
        siblings = expense_repo.list_by_period(2026, 9)
        for sibling in siblings:
            installments = inst_repo.list_by_expense(sibling.id)
            assert len(installments) == draft.total_installments
            assert sum(inst.amount for inst in installments) == sibling.total_amount


def _in_progress_split_draft(
    ids: tuple[int, int, int, list[int]], value_type: str = "total"
) -> ExpenseDraft:
    """Split draft of 12 installments already at the 5th (total 360_000 → 120_000 each)."""
    person_id, category_id, pm_id, debtor_ids = ids
    draft = _split_pix_draft(person_id, category_id, pm_id, debtor_ids)
    draft.total_amount = 360_000
    draft.total_installments = 12
    draft.current_installment = 5
    draft.value_type = value_type  # type: ignore[assignment]
    return draft


def test_split_from_fifth_each_sibling_persists_every_installment(
    session_factory: sessionmaker[Session],
) -> None:
    """Every sibling stores installments 1..12 (original numbers) (Req 7.6, 8.6).

    Contract change: installments 1..4 used to be skipped.
    """
    ids = _seed_split_prerequisites(session_factory)
    draft = _in_progress_split_draft(ids)

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert result.ok is True
    with unit_of_work(session_factory) as session:
        siblings = ExpenseRepository(session).list_by_period(2026, 9)
        assert len(siblings) == 3
        inst_repo = InstallmentRepository(session)
        for sibling in siblings:
            installments = inst_repo.list_by_expense(sibling.id)
            assert sorted(i.number for i in installments) == list(range(1, 13))


def test_split_from_fifth_keeps_full_part_total_and_installment_count(
    session_factory: sessionmaker[Session],
) -> None:
    """Each sibling's total_amount is the full total of its part, M stays 12."""
    ids = _seed_split_prerequisites(session_factory)
    draft = _in_progress_split_draft(ids)

    ExpenseFormViewModel(session_factory).save(draft)

    with unit_of_work(session_factory) as session:
        siblings = ExpenseRepository(session).list_by_period(2026, 9)

    assert [sib.total_amount for sib in siblings] == [120_000] * 3
    assert {sib.total_installments for sib in siblings} == {12}


def test_split_from_fifth_installment_value_type_persists_equal_amounts(
    session_factory: sessionmaker[Session],
) -> None:
    """value_type is shared by the parts: equal parcels of 10_000 in every sibling."""
    ids = _seed_split_prerequisites(session_factory)
    draft = _in_progress_split_draft(ids, value_type="installment")

    ExpenseFormViewModel(session_factory).save(draft)

    with unit_of_work(session_factory) as session:
        inst_repo = InstallmentRepository(session)
        for sibling in ExpenseRepository(session).list_by_period(2026, 9):
            installments = inst_repo.list_by_expense(sibling.id)
            assert {i.amount for i in installments} == {10_000}
            assert len(installments) == 12  # contract change: was 8 (5..12 only)
