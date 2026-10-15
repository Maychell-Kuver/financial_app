"""Smoke tests for domain entities and isolation check.

Verifies that each entity can be instantiated with expected field types and
defaults, and that the core package has no forbidden infrastructure imports.
"""

import pathlib
from datetime import date

from core.domain import Card, Expense, Installment, Payment


# ---------------------------------------------------------------------------
# Installment
# ---------------------------------------------------------------------------


def test_installment_defaults() -> None:
    inst = Installment(
        expense_id=1,
        number=1,
        amount=10_000,
        due_date=date(2026, 10, 10),
    )

    assert inst.id is None
    assert isinstance(inst.expense_id, int)
    assert isinstance(inst.number, int)
    assert isinstance(inst.amount, int)
    assert isinstance(inst.due_date, date)

    assert inst.expense_id == 1
    assert inst.number == 1
    assert inst.amount == 10_000
    assert inst.due_date == date(2026, 10, 10)


# ---------------------------------------------------------------------------
# Payment
# ---------------------------------------------------------------------------


def test_payment_defaults() -> None:
    pay = Payment(
        installment_id=1,
        date=date(2026, 10, 10),
        amount=5_000,
    )

    assert pay.id is None
    assert isinstance(pay.installment_id, int)
    assert isinstance(pay.date, date)
    assert isinstance(pay.amount, int)

    assert pay.installment_id == 1
    assert pay.date == date(2026, 10, 10)
    assert pay.amount == 5_000


# ---------------------------------------------------------------------------
# Expense
# ---------------------------------------------------------------------------


def test_expense_defaults() -> None:
    exp = Expense(
        name="Airbnb Chalé",
        total_amount=50_000,
        ref_month=9,
        ref_year=2026,
        person_id=1,
        category_id=2,
        payment_method_id=3,
        total_installments=1,
    )

    assert exp.id is None
    assert exp.group_id is None
    assert exp.debtor_id is None

    assert isinstance(exp.name, str)
    assert isinstance(exp.total_amount, int)
    assert isinstance(exp.ref_month, int)
    assert isinstance(exp.ref_year, int)
    assert isinstance(exp.person_id, int)
    assert isinstance(exp.category_id, int)
    assert isinstance(exp.payment_method_id, int)
    assert isinstance(exp.total_installments, int)


# ---------------------------------------------------------------------------
# Card
# ---------------------------------------------------------------------------


def test_card_defaults() -> None:
    card = Card(
        payment_method_id=1,
        nickname="Nubank",
        bank="Nubank",
        closing_day=3,
        due_day=10,
    )

    assert card.id is None
    assert isinstance(card.payment_method_id, int)
    assert isinstance(card.nickname, str)
    assert isinstance(card.bank, str)
    assert isinstance(card.closing_day, int)
    assert isinstance(card.due_day, int)

    assert card.payment_method_id == 1
    assert card.nickname == "Nubank"
    assert card.bank == "Nubank"
    assert card.closing_day == 3
    assert card.due_day == 10


# ---------------------------------------------------------------------------
# Isolation check — no forbidden infrastructure imports
# ---------------------------------------------------------------------------

_FORBIDDEN = ("sqlalchemy", "PySide6", "PyQt")
_CORE_SRC = (
    pathlib.Path(__file__).parent.parent.parent
    / "packages"
    / "core"
    / "src"
)


def test_no_forbidden_imports() -> None:
    """Assert that core domain code does not import infrastructure libs.

    Uses pathlib to walk all .py files under packages/core/src/ and checks
    for forbidden import names (sqlalchemy, PySide6, PyQt).
    """
    offending: list[str] = []

    for py_file in _CORE_SRC.rglob("*.py"):
        source = py_file.read_text(encoding="utf-8")
        for forbidden in _FORBIDDEN:
            if forbidden in source:
                offending.append(f"{py_file}: contains '{forbidden}'")

    assert not offending, (
        "Found forbidden infrastructure imports in core package:\n"
        + "\n".join(offending)
    )
