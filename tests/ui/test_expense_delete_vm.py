"""ExpenseDeleteViewModel: describe and delete an expense, plan or recurring series."""

import pytest
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import ExpenseRepository
from db.repositories.errors import RecordNotFoundError

from tests.ui.delete_support import (
    RECURRING_MONTHS,
    add_manual_payment,
    counts,
    expense_ids_by_month,
    failing_expense_delete,
    recurring_installment_ids,
    save_recurring_boleto,
)
from tests.ui.edit_support import (  # noqa: F401  (refs is a fixture)
    PURCHASE,
    create_expense,
    installment_amounts,
    installment_ids,
    paid_by_number,
    refs,
    stored_expense,
)
from tests.ui.rateio_support import (
    expenses_of,
    installments_of,
    rateio_draft,
    save_rateio,
    seed_rateio_refs,
)
from ui.viewmodels.expense_delete import ExpenseDeleteViewModel

SessionFactory = sessionmaker[Session]


def _vm(session_factory: SessionFactory) -> ExpenseDeleteViewModel:
    return ExpenseDeleteViewModel(session_factory)


def _plan(session_factory: SessionFactory, refs: dict[str, int], count: int = 4) -> int:
    """A boleto plan of ``count`` installments of 100,00; returns the expense id."""
    return create_expense(
        session_factory, refs, "boleto", installments=count, total=10_000 * count
    )


# ------------------------------------------------------------ single expense


def test_describe_a_single_expense(session_factory: SessionFactory, refs: dict[str, int]) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")

    info = _vm(session_factory).describe(installment_ids(session_factory, expense_id)[0])

    assert (info.kind, info.parts, info.affected_installments, info.paid_installments) == (
        "single", 1, 1, 0,
    )


def test_delete_a_single_expense_removes_everything_of_it(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")

    result = _vm(session_factory).delete(
        installment_ids(session_factory, expense_id)[0], "only_this"
    )

    assert result.ok is True
    assert result.removed_expenses == 1
    assert counts(session_factory) == (0, 0, 0)


def test_delete_leaves_other_expenses_alone(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    doomed = create_expense(session_factory, refs, "boleto")
    kept = create_expense(session_factory, refs, "boleto")

    _vm(session_factory).delete(installment_ids(session_factory, doomed)[0], "only_this")

    assert stored_expense(session_factory, kept) is not None
    assert stored_expense(session_factory, doomed) is None


def test_describe_an_unknown_installment_raises(session_factory: SessionFactory) -> None:
    with pytest.raises(RecordNotFoundError):
        _vm(session_factory).describe(987_654)


def test_delete_an_unknown_installment_reports_the_id(session_factory: SessionFactory) -> None:
    result = _vm(session_factory).delete(987_654, "only_this")

    assert result.ok is False
    assert "987654" in result.errors[0]


# ------------------------------------------------------------ installment plan


def test_describe_a_plan_counts_the_affected_installments_per_scope(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    ids = installment_ids(session_factory, _plan(session_factory, refs))
    vm = _vm(session_factory)

    counted = [vm.describe(ids[1], scope).affected_installments
               for scope in ("only_this", "this_and_following", "all")]

    assert vm.describe(ids[1]).kind == "plan"
    assert counted == [1, 3, 4]


def test_only_this_removes_one_installment_renumbers_and_recalculates(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = _plan(session_factory, refs)
    ids = installment_ids(session_factory, expense_id)

    result = _vm(session_factory).delete(ids[1], "only_this")

    stored = stored_expense(session_factory, expense_id)
    assert result.ok is True
    assert installment_ids(session_factory, expense_id) == [ids[0], ids[2], ids[3]]
    assert installment_amounts(session_factory, expense_id) == [10_000] * 3
    assert (stored.total_installments, stored.total_amount) == (3, 30_000)


def test_survivors_are_numbered_without_gaps(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = _plan(session_factory, refs)
    ids = installment_ids(session_factory, expense_id)

    _vm(session_factory).delete(ids[0], "only_this")

    assert [i.number for i in installments_of(session_factory, expense_id)] == [1, 2, 3]


def test_this_and_following_cuts_the_tail_of_the_plan(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = _plan(session_factory, refs)
    ids = installment_ids(session_factory, expense_id)

    _vm(session_factory).delete(ids[2], "this_and_following")

    stored = stored_expense(session_factory, expense_id)
    assert installment_ids(session_factory, expense_id) == ids[:2]
    assert (stored.total_installments, stored.total_amount) == (2, 20_000)


def test_this_and_following_from_the_first_removes_the_expense(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = _plan(session_factory, refs)

    result = _vm(session_factory).delete(
        installment_ids(session_factory, expense_id)[0], "this_and_following"
    )

    assert result.removed_expenses == 1
    assert counts(session_factory) == (0, 0, 0)


def test_all_removes_the_whole_plan(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    ids = installment_ids(session_factory, _plan(session_factory, refs))

    _vm(session_factory).delete(ids[3], "all")

    assert counts(session_factory) == (0, 0, 0)


# ------------------------------------------------------------ payments


def test_payments_of_deleted_installments_go_away_and_the_others_stay(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = _plan(session_factory, refs)
    ids = installment_ids(session_factory, expense_id)
    add_manual_payment(session_factory, ids[0], 1_000)
    add_manual_payment(session_factory, ids[1], 2_000)

    _vm(session_factory).delete(ids[1], "only_this")

    assert paid_by_number(session_factory, expense_id) == [1_000, 0, 0]


def test_describe_counts_manual_payments_only_inside_the_scope(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    ids = installment_ids(session_factory, _plan(session_factory, refs))
    add_manual_payment(session_factory, ids[2], 1_000)
    vm = _vm(session_factory)

    paid = [vm.describe(ids[0], scope).paid_installments
            for scope in ("only_this", "this_and_following", "all")]

    assert paid == [0, 1, 1]


def test_partial_manual_payment_is_deleted_with_the_expense(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "boleto")
    installment_id = installment_ids(session_factory, expense_id)[0]
    add_manual_payment(session_factory, installment_id, 500)
    vm = _vm(session_factory)

    assert vm.describe(installment_id).paid_installments == 1
    assert vm.delete(installment_id, "only_this").ok is True
    assert counts(session_factory) == (0, 0, 0)


def test_auto_payment_is_not_counted_as_manual_but_is_deleted(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = create_expense(session_factory, refs, "pix", purchase_date=PURCHASE)
    installment_id = installment_ids(session_factory, expense_id)[0]
    assert paid_by_number(session_factory, expense_id) == [9_000]
    vm = _vm(session_factory)

    assert vm.describe(installment_id).paid_installments == 0
    assert vm.delete(installment_id, "only_this").ok is True
    assert counts(session_factory) == (0, 0, 0)


# ------------------------------------------------------------ recurring series


def test_describe_a_recurring_month_counts_it_and_the_following(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    save_recurring_boleto(session_factory, refs)
    _nov, dec, _jan = recurring_installment_ids(session_factory)
    vm = _vm(session_factory)

    assert vm.describe(dec).kind == "recurring"
    assert vm.describe(dec, "only_this").affected_installments == 1
    assert vm.describe(dec, "this_and_following").affected_installments == 2


def test_recurring_only_this_removes_just_that_month(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    save_recurring_boleto(session_factory, refs)
    nov, dec, jan = recurring_installment_ids(session_factory)

    result = _vm(session_factory).delete(dec, "only_this")

    assert result.removed_expenses == 1
    assert recurring_installment_ids(session_factory) == [nov, jan]


def test_recurring_this_and_following_removes_that_month_and_later_ones(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    save_recurring_boleto(session_factory, refs)
    nov, dec, _jan = recurring_installment_ids(session_factory)

    result = _vm(session_factory).delete(dec, "this_and_following")

    assert result.removed_expenses == 2
    assert recurring_installment_ids(session_factory) == [nov]


def test_recurring_this_and_following_never_touches_earlier_months(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    save_recurring_boleto(session_factory, refs)
    _nov, _dec, jan = recurring_installment_ids(session_factory)

    _vm(session_factory).delete(jan, "this_and_following")

    assert len(expense_ids_by_month(session_factory)) == 2


def test_recurring_does_not_touch_another_series_or_a_plain_expense(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    save_recurring_boleto(session_factory, refs)
    save_recurring_boleto(session_factory, refs)
    plain = create_expense(session_factory, refs, "boleto")
    nov = recurring_installment_ids(session_factory, [(2026, 11)])[0]

    _vm(session_factory).delete(nov, "this_and_following")

    assert stored_expense(session_factory, plain) is not None
    assert counts(session_factory)[0] == 3 + 1  # one whole series + the plain one


def test_recurring_does_not_offer_the_all_scope(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    save_recurring_boleto(session_factory, refs)
    dec = recurring_installment_ids(session_factory)[1]

    result = _vm(session_factory).delete(dec, "all")

    assert result.ok is False
    assert "all" in result.errors[0]
    assert counts(session_factory)[0] == 3


def test_a_legacy_recurring_expense_without_recurrence_id_is_a_single_one(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    save_recurring_boleto(session_factory, refs)
    with_unlinked = recurring_installment_ids(session_factory)
    with session_factory() as session:
        for expense in ExpenseRepository(session).list_by_period(2026, 12):
            expense.recurrence_id = None
            ExpenseRepository(session).update(expense)
        session.commit()
    vm = _vm(session_factory)

    assert vm.describe(with_unlinked[1]).kind == "single"
    vm.delete(with_unlinked[1], "this_and_following")

    assert recurring_installment_ids(session_factory) == [with_unlinked[0], with_unlinked[2]]


# ------------------------------------------------------------ rateio


def _boleto_rateio(session_factory: SessionFactory, **overrides: object) -> dict[str, int]:
    refs = seed_rateio_refs(session_factory)
    draft = rateio_draft(refs, debtors=["richard"], method="boleto", total=9_000)
    for key, value in overrides.items():
        setattr(draft, key, value)
    save_rateio(session_factory, draft)
    return refs


def test_describe_a_rateio_reports_its_parts(session_factory: SessionFactory) -> None:
    _boleto_rateio(session_factory)
    first = installments_of(session_factory, expenses_of(session_factory)[0].id)[0]

    info = _vm(session_factory).describe(first.id)

    assert (info.kind, info.parts, info.affected_installments) == ("single", 2, 2)


def test_deleting_one_part_of_a_rateio_deletes_every_part(
    session_factory: SessionFactory,
) -> None:
    _boleto_rateio(session_factory)
    second = installments_of(session_factory, expenses_of(session_factory)[1].id)[0]

    result = _vm(session_factory).delete(second.id, "only_this")

    assert result.removed_expenses == 2
    assert counts(session_factory) == (0, 0, 0)


def test_rateio_plan_removes_the_same_installment_from_every_part(
    session_factory: SessionFactory,
) -> None:
    _boleto_rateio(session_factory, total_installments=3, value_type="total")
    parts = expenses_of(session_factory)
    clicked = installments_of(session_factory, parts[0].id)[1]

    _vm(session_factory).delete(clicked.id, "only_this")

    for part in parts:
        assert [i.number for i in installments_of(session_factory, part.id)] == [1, 2]
        assert stored_expense(session_factory, part.id).total_installments == 2


def test_rateio_paid_installments_count_every_part(session_factory: SessionFactory) -> None:
    _boleto_rateio(session_factory)
    parts = expenses_of(session_factory)
    firsts = [installments_of(session_factory, p.id)[0] for p in parts]
    for first in firsts:
        add_manual_payment(session_factory, first.id)

    assert _vm(session_factory).describe(firsts[0].id).paid_installments == 2


def test_rateio_recurring_this_and_following_removes_every_part_of_those_months(
    session_factory: SessionFactory,
) -> None:
    refs = seed_rateio_refs(session_factory)
    draft = rateio_draft(refs, debtors=["richard"], method="boleto", total=9_000)
    draft.recurrence_months = 3
    save_rateio(session_factory, draft)
    months = [(2026, 12), (2027, 1), (2027, 2)]
    january = installments_of(session_factory, expenses_of(session_factory, 2027, 1)[0].id)[0]

    result = _vm(session_factory).delete(january.id, "this_and_following")

    assert result.removed_expenses == 4
    assert len(expense_ids_by_month(session_factory, months)) == 2  # December's parts


# ------------------------------------------------------------ failure


def test_a_database_failure_rolls_everything_back(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = _plan(session_factory, refs)
    ids = installment_ids(session_factory, expense_id)
    add_manual_payment(session_factory, ids[0])
    before = counts(session_factory)

    with failing_expense_delete(session_factory):
        result = _vm(session_factory).delete(ids[0], "all")

    assert result.ok is False
    assert result.removed_expenses == 0
    assert "sqlalchemy" not in result.errors[0].lower()
    assert counts(session_factory) == before
