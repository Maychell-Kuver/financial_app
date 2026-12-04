"""Repository tests for the Vale (voucher card) tables (voucher-card feature).

RED phase: ``VoucherCardRepository`` / ``RechargeTermRepository`` do not exist
yet, and neither do the ``voucher_*`` tables. Runs on a real migrated SQLite.
"""

import pytest
from sqlalchemy.orm import Session

from core.domain import RechargeTerm, VoucherCard

from db.repositories import (
    InvalidRecordValueError,
    PaymentMethodRepository,
    PersonRepository,
    RechargeTermRepository,
    RecordNotFoundError,
    VoucherCardRepository,
)


@pytest.fixture
def owner_id(session: Session) -> int:
    return PersonRepository(session).add(name="Sueli")


def _new_voucher(session: Session, owner_id: int, nickname: str = "Alelo") -> VoucherCard:
    method_id = PaymentMethodRepository(session).add(name=nickname, type="voucher")
    return VoucherCardRepository(session).add(
        VoucherCard(payment_method_id=method_id, nickname=nickname, owner_person_id=owner_id)
    )


def _term(voucher_id: int, year: int = 2026, month: int = 12,
          amount: int = 80_000, day: int = 5) -> RechargeTerm:
    return RechargeTerm(voucher_id, year, month, amount, day)


# --- VoucherCardRepository --------------------------------------------------


def test_add_returns_voucher_with_generated_id(session: Session, owner_id: int) -> None:
    saved = _new_voucher(session, owner_id)

    assert saved.id is not None
    assert (saved.nickname, saved.owner_person_id) == ("Alelo", owner_id)


def test_get_and_get_by_payment_method(session: Session, owner_id: int) -> None:
    saved = _new_voucher(session, owner_id)
    repo = VoucherCardRepository(session)

    assert repo.get(saved.id) == saved
    assert repo.get_by_payment_method(saved.payment_method_id) == saved
    assert repo.get(9999) is None
    assert repo.get_by_payment_method(9999) is None


def test_list_all_is_ordered_by_id(session: Session, owner_id: int) -> None:
    first = _new_voucher(session, owner_id, "Zeta")
    second = _new_voucher(session, owner_id, "Alfa")

    assert VoucherCardRepository(session).list_all() == [first, second]
    assert VoucherCardRepository(session).list_all() != [second, first]


def test_update_changes_nickname_and_owner_only(session: Session, owner_id: int) -> None:
    other = PersonRepository(session).add(name="Pai")
    saved = _new_voucher(session, owner_id)

    updated = VoucherCardRepository(session).update(
        VoucherCard(saved.payment_method_id, "Sodexo", other, id=saved.id)
    )

    assert (updated.nickname, updated.owner_person_id) == ("Sodexo", other)
    assert updated.payment_method_id == saved.payment_method_id


def test_update_unknown_id_raises_not_found(session: Session, owner_id: int) -> None:
    with pytest.raises(RecordNotFoundError, match="9999"):
        VoucherCardRepository(session).update(VoucherCard(1, "X", owner_id, id=9999))


def test_delete_removes_only_the_voucher_row(session: Session, owner_id: int) -> None:
    saved = _new_voucher(session, owner_id)

    VoucherCardRepository(session).delete(saved.id)

    assert VoucherCardRepository(session).get(saved.id) is None
    assert PaymentMethodRepository(session).find_id_by_name_casefold("Alelo") is not None


def test_delete_unknown_id_raises_not_found(session: Session) -> None:
    with pytest.raises(RecordNotFoundError, match="404"):
        VoucherCardRepository(session).delete(404)


# --- RechargeTermRepository -------------------------------------------------


def test_upsert_inserts_a_new_month(session: Session, owner_id: int) -> None:
    voucher = _new_voucher(session, owner_id)

    saved = RechargeTermRepository(session).upsert(_term(voucher.id))

    assert saved.id is not None
    assert RechargeTermRepository(session).list_for_voucher(voucher.id) == [saved]


def test_upsert_same_month_replaces_amount_and_day(session: Session, owner_id: int) -> None:
    voucher = _new_voucher(session, owner_id)
    repo = RechargeTermRepository(session)
    first = repo.upsert(_term(voucher.id, amount=80_000, day=5))

    second = repo.upsert(_term(voucher.id, amount=90_000, day=10))

    terms = repo.list_for_voucher(voucher.id)
    assert len(terms) == 1
    assert (second.id, second.amount_centavos, second.recharge_day) == (first.id, 90_000, 10)
    assert terms == [second]


def test_list_for_voucher_orders_by_year_then_month(session: Session, owner_id: int) -> None:
    voucher = _new_voucher(session, owner_id)
    repo = RechargeTermRepository(session)
    for year, month in ((2027, 1), (2026, 12), (2026, 3)):
        repo.upsert(_term(voucher.id, year, month))

    ordered = [(t.valid_from_year, t.valid_from_month) for t in repo.list_for_voucher(voucher.id)]

    assert ordered == [(2026, 3), (2026, 12), (2027, 1)]


def test_list_for_voucher_only_returns_that_voucher(session: Session, owner_id: int) -> None:
    mine, other = _new_voucher(session, owner_id, "A"), _new_voucher(session, owner_id, "B")
    repo = RechargeTermRepository(session)
    repo.upsert(_term(mine.id))
    repo.upsert(_term(other.id, month=1))

    assert [t.voucher_card_id for t in repo.list_for_voucher(mine.id)] == [mine.id]


def test_update_corrects_a_term_by_id(session: Session, owner_id: int) -> None:
    voucher = _new_voucher(session, owner_id)
    repo = RechargeTermRepository(session)
    saved = repo.upsert(_term(voucher.id))

    fixed = repo.update(
        RechargeTerm(voucher.id, saved.valid_from_year, saved.valid_from_month, 55_000, 20, id=saved.id)
    )

    assert (fixed.amount_centavos, fixed.recharge_day) == (55_000, 20)
    assert repo.list_for_voucher(voucher.id) == [fixed]


def test_update_unknown_id_raises_not_found(session: Session, owner_id: int) -> None:
    voucher = _new_voucher(session, owner_id)

    with pytest.raises(RecordNotFoundError, match="777"):
        RechargeTermRepository(session).update(
            RechargeTerm(voucher.id, 2026, 12, 1_000, 5, id=777)
        )


def test_delete_for_voucher_removes_every_term(session: Session, owner_id: int) -> None:
    voucher = _new_voucher(session, owner_id)
    repo = RechargeTermRepository(session)
    repo.upsert(_term(voucher.id, month=1))
    repo.upsert(_term(voucher.id, month=2))

    repo.delete_for_voucher(voucher.id)

    assert repo.list_for_voucher(voucher.id) == []


@pytest.mark.parametrize("day", [0, 32, -1])
def test_invalid_day_is_rejected_with_value_in_message(
    session: Session, owner_id: int, day: int
) -> None:
    voucher = _new_voucher(session, owner_id)

    with pytest.raises(InvalidRecordValueError, match=str(day)):
        RechargeTermRepository(session).upsert(_term(voucher.id, day=day))


@pytest.mark.parametrize("amount", [0, -100])
def test_non_positive_amount_is_rejected_with_value_in_message(
    session: Session, owner_id: int, amount: int
) -> None:
    voucher = _new_voucher(session, owner_id)

    with pytest.raises(InvalidRecordValueError, match=str(amount)):
        RechargeTermRepository(session).upsert(_term(voucher.id, amount=amount))


@pytest.mark.parametrize("month", [0, 13])
def test_invalid_month_is_rejected(session: Session, owner_id: int, month: int) -> None:
    voucher = _new_voucher(session, owner_id)

    with pytest.raises(InvalidRecordValueError, match=str(month)):
        RechargeTermRepository(session).upsert(_term(voucher.id, month=month))


@pytest.mark.parametrize("day", [1, 31])
def test_boundary_days_are_accepted(session: Session, owner_id: int, day: int) -> None:
    voucher = _new_voucher(session, owner_id)

    saved = RechargeTermRepository(session).upsert(_term(voucher.id, day=day))

    assert saved.recharge_day == day


# --- consider_in_tithe / consider_in_offering -------------------------------


def _voucher_with_flags(
    session: Session, owner_id: int, tithe: bool, offering: bool
) -> VoucherCard:
    method_id = PaymentMethodRepository(session).add(name="Flags", type="voucher")
    return VoucherCardRepository(session).add(
        VoucherCard(
            payment_method_id=method_id,
            nickname="Flags",
            owner_person_id=owner_id,
            consider_in_tithe=tithe,
            consider_in_offering=offering,
        )
    )


@pytest.mark.parametrize(("tithe", "offering"), [(False, False), (True, False),
                                                 (False, True), (True, True)])
def test_pay_flags_round_trip_through_add_get_and_list_all(
    session: Session, owner_id: int, tithe: bool, offering: bool
) -> None:
    saved = _voucher_with_flags(session, owner_id, tithe, offering)
    repo = VoucherCardRepository(session)

    assert (saved.consider_in_tithe, saved.consider_in_offering) == (tithe, offering)
    assert repo.get(saved.id) == saved
    assert repo.list_all() == [saved]


def test_pay_flags_default_to_false_when_not_given(session: Session, owner_id: int) -> None:
    saved = _new_voucher(session, owner_id)

    assert (saved.consider_in_tithe, saved.consider_in_offering) == (False, False)


def test_update_changes_the_pay_flags(session: Session, owner_id: int) -> None:
    saved = _voucher_with_flags(session, owner_id, False, False)

    updated = VoucherCardRepository(session).update(
        VoucherCard(saved.payment_method_id, saved.nickname, owner_id, saved.id, True, True)
    )

    assert (updated.consider_in_tithe, updated.consider_in_offering) == (True, True)
    assert VoucherCardRepository(session).get(saved.id) == updated
