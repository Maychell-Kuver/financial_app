"""Contract of tests/pbt.py — dev/ci example budgets for slow property tests.

Property tests that hit SQLite or Qt cost ~10-40ms per example. The `dev`
profile (default) caps their example count for a fast local loop; the `ci`
profile (HYPOTHESIS_PROFILE=ci) runs the full count the test asked for.
"""

import pytest
from hypothesis import HealthCheck

from tests.pbt import DEV_MAX_EXAMPLES, PROFILE_ENV_VAR, pbt_settings


def test_dev_is_the_default_profile_and_caps_examples() -> None:
    assert pbt_settings(100, environ={}).max_examples == DEV_MAX_EXAMPLES


def test_dev_profile_caps_examples() -> None:
    environ = {PROFILE_ENV_VAR: "dev"}
    assert pbt_settings(100, environ=environ).max_examples == DEV_MAX_EXAMPLES


def test_dev_profile_keeps_budgets_already_below_the_cap() -> None:
    small = DEV_MAX_EXAMPLES - 5
    assert pbt_settings(small, environ={}).max_examples == small


def test_ci_profile_runs_the_requested_examples() -> None:
    environ = {PROFILE_ENV_VAR: "ci"}
    assert pbt_settings(100, environ=environ).max_examples == 100


def test_extra_settings_are_forwarded() -> None:
    built = pbt_settings(
        100,
        environ={},
        deadline=None,
        suppress_health_check=[HealthCheck.function_scoped_fixture],
    )
    assert built.deadline is None
    assert HealthCheck.function_scoped_fixture in built.suppress_health_check


def test_unknown_profile_is_rejected_with_value_and_choices() -> None:
    with pytest.raises(ValueError) as excinfo:
        pbt_settings(100, environ={PROFILE_ENV_VAR: "turbo"})
    message = str(excinfo.value)
    assert "turbo" in message
    assert "dev" in message and "ci" in message


def test_dev_cap_is_smaller_than_the_ci_budget() -> None:
    assert 0 < DEV_MAX_EXAMPLES < 100
