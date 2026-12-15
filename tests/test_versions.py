"""Version checks for the person-registration release.

Validates: Requirements 8.1
"""

import re
import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

# Expected versions after the person-registration release (spec task 12.1),
# plus a PATCH bump for moving the per-package `dev` extras to the root
# `[dependency-groups]` (test tooling only, no behavior change), and another
# PATCH bump for the test-suite speed-up (shared template DB fixtures, dev/ci
# Hypothesis budgets, pytest-xdist; test tooling only, no behavior change),
# plus a MINOR bump of core/db/ui for the Vale (voucher card) feature,
# plus a MINOR bump of core/db/ui (PATCH desktop) for auto-paid immediate expenses,
# plus a MINOR bump of ui for recurring purchases and hidden Vale installments,
# plus a MINOR bump of core/db/ui/desktop for the Vale "consider in tithe/offering" flags,
# plus a MINOR bump of core/db/ui/desktop for person roles (can_own / can_be_debtor),
# plus a PATCH bump of core/ui/desktop for rounding tithe/offering up to the centavo,
# plus a MINOR bump of ui for the bottom nav bar and the category donut chart report,
# plus a PATCH bump of ui so the report counts every bill (debtor parts included),
# plus a MINOR bump of ui for the unused salary/Vale slices and the debtor checkbox,
# plus a MINOR bump of ui for the report grouped by payment method,
# plus a MINOR bump of db/ui/desktop for category registration (active flag,
# built-in "Devem", Categorias dialog),
# plus a MINOR bump of core/db/ui/desktop for editing an expense by double click,
# plus a MINOR bump of ui for the month buttons selector,
# plus a MINOR bump of desktop for the PyInstaller onedir release build,
# plus a MINOR bump of core/ui (PATCH desktop) for the current installment
# anchoring the schedule, earlier installments saved as paid and the compact preview,
# plus a MINOR bump of ui for the per-debtor month report (total / paid / open),
# plus a PATCH bump of ui so the donut counts debtor parts by their open amount only,
# plus a PATCH bump of core so the credit competence is the first due month minus one,
# plus a MINOR bump of core/db/ui/desktop for the rateio (shared bill) feature,
# plus a PATCH bump of ui so a rateio also works for recurring bills,
# plus a MINOR bump of ui (PATCH desktop) for the bigger base font and the
# content-fitted expenses table columns,
# plus a PATCH bump of ui for the lighter odd rows (striped expenses table),
# plus a MINOR bump of core/db/ui (PATCH desktop) for deleting an expense
# (recurrence_id column, scope questions for plans and recurring series),
# plus a PATCH bump of ui for lowering the base font from 14 pt to 12 pt,
# plus a PATCH bump of ui so the year spin shows all four digits,
# plus a MINOR bump of core/ui (PATCH desktop) for the tithe/offering coming
# from Vales (people dialog section, net salary in the list and the budget),
# plus a MINOR bump of ui (PATCH desktop) for the Total Dízimo / Total Oferta
# columns of the people list,
# plus a PATCH bump of ui so the people dialog opens wide enough for every column,
# plus a MINOR bump of core/ui (PATCH desktop) for showing every Vale with its
# recharge in the person dialog and adding the recharge to the net salary,
# plus a PATCH bump of ui so every table dialog (Cartões, Categorias, Pessoas,
# Vales) opens sized to its columns and rows, capped at the screen,
# plus a MINOR bump of ui for the new-expense dialog prefilled with the last save,
# plus a PATCH bump of ui so the report shows one unused slice per Vale,
# plus a MINOR bump of ui/desktop for the multi-field filter of the expenses table,
# plus a MINOR bump of ui for alphabetical selection lists and registration tables,
# plus a MINOR bump of ui/desktop for click-to-sort columns in the expenses table,
# plus a MINOR bump of ui for the two-column, fitted rateio participant list,
# plus a PATCH bump of ui so that list stops flipping columns and eliding names,
# plus a PATCH bump of ui so clicking a participant's name toggles its box,
# plus a MINOR bump of ui for the filtered total (with status breakdown),
# plus a PATCH bump of ui so the filter bar no longer stops the window from maximizing,
# plus a PATCH bump of ui moving the filtered total to the right of the combo row,
# plus a PATCH bump of ui for the one-line result summary (count and total) on the left of the second row,
# plus a MINOR bump of ui for the Relatórios tables with columns fitted to their text,
# plus a MINOR bump of core/db/ui (PATCH desktop) for the expense items
# (Simples/Detalhado mode, item catalog with groups, subgroups and products),
# plus a MINOR bump of core/ui for typed product/group/subgroup names in the
# items window (filter while typing, missing names registered on "Adicionar"),
# plus a PATCH bump of ui so a typed date needs a four-digit year and expense
# dates start in 2020 ("15/12/206" was saved as the year 206),
# plus a MINOR bump of ui for the category report dropdown (group and subgroup
# totals of the detailed purchases),
# plus a MINOR bump of ui for the per-debtor expenses dropdown in the Relatórios
# debtor table,
# plus a MINOR bump of ui for editing an item in the items window,
# plus a MINOR bump of ui for the payment-method report dropdown (categories),
# plus a MINOR bump of core/db/ui for debts to a person (creditor role, payment
# info, the "Em aberto" report and marking installments as paid),
# plus a MINOR bump of ui for the report type tab bar replacing the "Agrupar por" combo,
# plus a PATCH bump of ui so the expenses table re-reads when returning to Gastos
# (a payment made in Relatórios stayed "Pendente"),
# plus a MINOR bump of ui for changing the status of several selected expenses
# (buttons above the table, rateio summary pays every part) and in the edit dialog,
# plus a MINOR bump of desktop for the v0.15.0 release build (Windows onedir exe).
EXPECTED_PYPROJECT_VERSIONS: dict[str, str] = {
    "packages/core/pyproject.toml": "0.17.0",
    "packages/db/pyproject.toml": "0.17.0",
    "packages/ui/pyproject.toml": "0.49.0",
    "apps/desktop/pyproject.toml": "0.15.0",
}

DESKTOP_INIT = "apps/desktop/src/desktop/__init__.py"
DESKTOP_EXPECTED_VERSION = "0.15.0"


def _read_pyproject_version(relative_path: str) -> str:
    """Return the ``[project].version`` declared in a pyproject.toml."""
    with (REPO_ROOT / relative_path).open("rb") as handle:
        return tomllib.load(handle)["project"]["version"]


@pytest.mark.parametrize(
    ("relative_path", "expected"), sorted(EXPECTED_PYPROJECT_VERSIONS.items())
)
def test_pyproject_version(relative_path: str, expected: str) -> None:
    assert _read_pyproject_version(relative_path) == expected


def test_desktop_dunder_version() -> None:
    source = (REPO_ROOT / DESKTOP_INIT).read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*"([^"]+)"', source, re.MULTILINE)
    assert match is not None, f"__version__ not found in {DESKTOP_INIT}"
    assert match.group(1) == DESKTOP_EXPECTED_VERSION
