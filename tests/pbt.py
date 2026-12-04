"""Example budgets for slow (SQLite/Qt-bound) Hypothesis property tests.

Each example of these tests touches a real database or Qt widgets, so 100
examples per property dominated the suite time. Profiles, chosen through the
HYPOTHESIS_PROFILE environment variable:

- ``dev`` (default): caps every budget at DEV_MAX_EXAMPLES for a fast local loop.
- ``ci``: runs exactly the budget the test requested (the original coverage).

Pure property tests (tests/core, formatting, validation) are cheap and keep
using ``hypothesis.settings`` directly.
"""

import os
from collections.abc import Mapping

from hypothesis import settings

PROFILE_ENV_VAR = "HYPOTHESIS_PROFILE"
DEV_MAX_EXAMPLES = 20
_PROFILES = ("dev", "ci")


def _profile(environ: Mapping[str, str]) -> str:
    """Return the active profile name, rejecting unknown values."""
    profile = environ.get(PROFILE_ENV_VAR, "dev")
    if profile not in _PROFILES:
        raise ValueError(
            f"{PROFILE_ENV_VAR}={profile!r} is not a known profile; "
            f"expected one of {_PROFILES}"
        )
    return profile


def pbt_settings(
    max_examples: int,
    *,
    environ: Mapping[str, str] = os.environ,
    **overrides: object,
) -> settings:
    """Build Hypothesis settings whose example budget follows the profile.

    Example:
        >>> pbt_settings(100, environ={"HYPOTHESIS_PROFILE": "ci"}).max_examples
        100
    """
    budget = max_examples
    if _profile(environ) == "dev":
        budget = min(max_examples, DEV_MAX_EXAMPLES)
    return settings(max_examples=budget, **overrides)
