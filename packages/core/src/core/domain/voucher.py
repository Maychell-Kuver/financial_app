from dataclasses import dataclass, field


@dataclass
class VoucherCard:
    """A Vale (meal/food/multi-benefit voucher) card tied to one household member.

    Unlike ``Card`` it has no closing or due day: spending is settled on the
    purchase date, like debit. The recharge schedule lives in ``RechargeTerm``.

    ``consider_in_tithe`` / ``consider_in_offering`` record whether the owner
    wants this Vale counted in their tithe / offering. They come after ``id`` so
    existing positional constructions keep working.

    Example:
        >>> VoucherCard(payment_method_id=4, nickname="Alelo", owner_person_id=2)
        VoucherCard(payment_method_id=4, nickname='Alelo', owner_person_id=2, id=None, consider_in_tithe=False, consider_in_offering=False)
    """

    payment_method_id: int
    nickname: str  # non-empty
    owner_person_id: int
    id: int | None = field(default=None)
    consider_in_tithe: bool = False
    consider_in_offering: bool = False


@dataclass(frozen=True)
class RechargeTerm:
    """Recharge amount and day in force from a month onwards (a "vigência").

    A new term is added only when the amount or the day changes, so past months
    keep the values that were true back then. Money is integer centavos.

    Example:
        >>> RechargeTerm(voucher_card_id=1, valid_from_year=2026, valid_from_month=12,
        ...              amount_centavos=80000, recharge_day=5).recharge_day
        5
    """

    voucher_card_id: int
    valid_from_year: int
    valid_from_month: int  # 1-12
    amount_centavos: int  # > 0
    recharge_day: int  # 1-31
    id: int | None = field(default=None)
