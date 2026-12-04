"""Pure rule: a Vale counts toward tithe/offering only if its owner pays them."""

import pytest

from ui.viewmodels.voucher_pay_flags import effective_pay_flags


@pytest.mark.parametrize(
    ("owner_tither", "owner_offerer", "want_tithe", "want_offering", "expected"),
    [
        (True, True, True, True, (True, True)),
        (True, True, False, True, (False, True)),
        (True, False, True, True, (True, False)),
        (False, True, True, True, (False, True)),
        (False, False, True, True, (False, False)),
        (True, True, False, False, (False, False)),
    ],
)
def test_flag_survives_only_when_the_owner_has_the_matching_role(
    owner_tither: bool,
    owner_offerer: bool,
    want_tithe: bool,
    want_offering: bool,
    expected: tuple[bool, bool],
) -> None:
    result = effective_pay_flags(owner_tither, owner_offerer, want_tithe, want_offering)

    assert result == expected
