"""Tests for the value-type conversion done at the view boundary.

``draft_from_dialog`` only reads a handful of widget methods, so the tests use
named fake widgets instead of a real QApplication-backed dialog.
"""

from dataclasses import dataclass, field

from hypothesis import given, settings
from hypothesis import strategies as st

from ui.dto import CardRef, CategoryRef, PaymentMethodRef, PersonRef
from ui.formatting import centavos_to_reais_str
from ui.windows._expense_dialog_build import DialogReferences, draft_from_dialog


@dataclass
class FakeText:
    value: str

    def text(self) -> str:
        return self.value


@dataclass
class FakeSpin:
    current: int

    def value(self) -> int:
        return self.current


@dataclass
class FakeCombo:
    data: object

    def currentData(self) -> object:
        return self.data


@dataclass
class FakeCheck:
    checked: bool = False

    def isChecked(self) -> bool:
        return self.checked


@dataclass
class FakeDialog:
    name_edit: FakeText
    amount_edit: FakeText
    installments_spin: FakeSpin
    purchase_date_edit: FakeText
    due_date_edit: FakeText
    person_combo: FakeCombo
    category_combo: FakeCombo
    payment_method_combo: FakeCombo
    modality_combo: FakeCombo
    debtor_combo: FakeCombo
    value_type_combo: FakeCombo
    current_installment_spin: FakeSpin
    # Recurrence widgets (setup only): default is "not recurring".
    recurring_combo: FakeCombo = field(default_factory=lambda: FakeCombo(False))
    recurrence_months_spin: FakeSpin = field(default_factory=lambda: FakeSpin(12))
    # Rateio checkbox (setup only): default is "no rateio".
    split_check: FakeCheck = field(default_factory=FakeCheck)
    # Simples/Detalhado selector and items (setup only): default is simple mode.
    mode_combo: FakeCombo = field(default_factory=lambda: FakeCombo("simple"))
    items: list = field(default_factory=list)


REFS = DialogReferences(
    people=[PersonRef(id=1, name="Ana")],
    categories=[CategoryRef(id=1, name="Mercado", requires_debtor=False)],
    payment_methods=[PaymentMethodRef(id=1, name="Pix", type="pix")],
    cards=[],
)


def make_dialog(
    centavos: int, installments: int, value_type: str, current: int = 1
) -> FakeDialog:
    return FakeDialog(
        name_edit=FakeText("Compra"),
        amount_edit=FakeText(centavos_to_reais_str(centavos)),
        installments_spin=FakeSpin(installments),
        purchase_date_edit=FakeText("10/10/2026"),
        due_date_edit=FakeText(""),
        person_combo=FakeCombo(1),
        category_combo=FakeCombo(1),
        payment_method_combo=FakeCombo(1),
        modality_combo=FakeCombo("credit"),
        debtor_combo=FakeCombo(None),
        value_type_combo=FakeCombo(value_type),
        current_installment_spin=FakeSpin(current),
    )


def build(dialog: FakeDialog, card: CardRef | None = None):
    return draft_from_dialog(dialog, REFS, card)


def test_installment_mode_multiplies_by_installments() -> None:
    draft = build(make_dialog(10000, 12, "installment"))
    assert draft.total_amount == 120000
    assert draft.value_type == "installment"


def test_total_mode_keeps_entered_value() -> None:
    draft = build(make_dialog(100000, 12, "total"))
    assert draft.total_amount == 100000
    assert draft.value_type == "total"


def test_single_installment_forces_total_mode() -> None:
    draft = build(make_dialog(10000, 1, "installment"))
    assert draft.value_type == "total"
    assert draft.total_amount == 10000


def test_current_installment_copied_from_spin() -> None:
    draft = build(make_dialog(10000, 12, "total", current=5))
    assert draft.current_installment == 5


# Feature: installment-value-mode, Property 1: conversion yields the full total
# **Validates: Requirements 1.5, 1.7**
@settings(max_examples=100)
@given(
    centavos=st.integers(min_value=1, max_value=10_000_000),
    installments=st.integers(min_value=1, max_value=360),
    value_type=st.sampled_from(["installment", "total"]),
)
def test_property_conversion_produces_full_total(
    centavos: int, installments: int, value_type: str
) -> None:
    draft = build(make_dialog(centavos, installments, value_type))
    multiplies = value_type == "installment" and installments > 1
    expected = centavos * installments if multiplies else centavos
    assert draft.total_amount == expected
