"""Rateio through ExpenseFormViewModel: validation and persistence.

Examples from the request: a 90,00 electricity bill paid by Pix split among
Maychell, Richard and Sueli (30,00 each) and a 12x R$ 600,00 Airbnb split
between Maychell and Sueli (two expenses of 12 installments of R$ 300,00).
"""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.rateio_support import (
    expenses_of,
    installments_of,
    rateio_draft,
    save_rateio,
    seed_rateio_refs,
)
from ui.dto import ExpenseDraft
from ui.viewmodels.expense_form import ExpenseFormViewModel

SessionFactory = sessionmaker[Session]


def test_draft_includes_the_owner_by_default(session_factory: SessionFactory) -> None:
    refs = seed_rateio_refs(session_factory)
    draft = rateio_draft(refs, debtors=["richard"])
    assert draft.split_include_owner is True
    plain = ExpenseDraft(**{**draft.__dict__, "split": False, "split_debtor_ids": []})
    assert plain.split_include_owner is True


def test_bill_among_owner_and_two_debtors_is_30_each(
    session_factory: SessionFactory,
) -> None:
    refs = seed_rateio_refs(session_factory)

    save_rateio(session_factory, rateio_draft(refs, debtors=["richard", "sueli"]))

    parts = expenses_of(session_factory)
    assert [p.total_amount for p in parts] == [3_000, 3_000, 3_000]
    assert {p.debtor_id for p in parts} == {None, refs["richard"], refs["sueli"]}
    assert {p.name for p in parts} == {"Conta de luz"}
    assert {p.payment_method_id for p in parts} == {refs["pix"]}
    assert {p.person_id for p in parts} == {refs["maychell"]}
    assert len({p.group_id for p in parts}) == 1 and parts[0].group_id is not None


def test_each_part_has_one_installment_with_its_own_share(
    session_factory: SessionFactory,
) -> None:
    refs = seed_rateio_refs(session_factory)
    save_rateio(session_factory, rateio_draft(refs, debtors=["richard", "sueli"]))

    for part in expenses_of(session_factory):
        assert [i.amount for i in installments_of(session_factory, part.id)] == [3_000]


def test_owner_can_be_left_out_of_the_split(session_factory: SessionFactory) -> None:
    refs = seed_rateio_refs(session_factory)

    saved_id = save_rateio(
        session_factory,
        rateio_draft(
            refs, debtors=["richard", "sueli"], include_owner=False, total=9_001
        ),
    )

    parts = expenses_of(session_factory)
    assert [p.total_amount for p in parts] == [4_501, 4_500]
    assert None not in {p.debtor_id for p in parts}
    assert {p.person_id for p in parts} == {refs["maychell"]}
    assert saved_id == parts[0].id


def test_airbnb_12x_600_between_owner_and_sueli(
    session_factory: SessionFactory,
) -> None:
    refs = seed_rateio_refs(session_factory)
    draft = rateio_draft(
        refs,
        debtors=["sueli"],
        name="Airbnb",
        total=60_000 * 12,
        installments=12,
        method="boleto",
        value_type="installment",
    )

    save_rateio(session_factory, draft)

    parts = expenses_of(session_factory)
    assert len(parts) == 2
    assert {p.debtor_id for p in parts} == {None, refs["sueli"]}
    for part in parts:
        installments = installments_of(session_factory, part.id)
        assert part.total_amount == 360_000
        assert [i.amount for i in installments] == [30_000] * 12


def test_one_participant_only_is_rejected_naming_the_count(
    session_factory: SessionFactory,
) -> None:
    refs = seed_rateio_refs(session_factory)
    draft = rateio_draft(refs, debtors=["sueli"], include_owner=False)

    errors = ExpenseFormViewModel().validate(draft)

    assert any("2 participantes" in error and "1" in error for error in errors)


def test_owner_plus_one_debtor_is_valid(session_factory: SessionFactory) -> None:
    refs = seed_rateio_refs(session_factory)

    draft = rateio_draft(refs, debtors=["sueli"])

    assert ExpenseFormViewModel().validate(draft) == []


def test_invalid_rateio_persists_nothing(session_factory: SessionFactory) -> None:
    refs = seed_rateio_refs(session_factory)
    draft = rateio_draft(refs, debtors=["sueli"], include_owner=False)

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert result.ok is False
    assert expenses_of(session_factory) == []


def test_owner_listed_as_debtor_is_rejected(session_factory: SessionFactory) -> None:
    refs = seed_rateio_refs(session_factory)
    draft = rateio_draft(refs, debtors=["sueli"])
    draft.split_debtor_ids.append(refs["maychell"])

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert result.ok is False
    assert expenses_of(session_factory) == []
