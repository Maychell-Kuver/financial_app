"""Spending grouped by payment method (the report's second grouping).

A group is a payment method, split by modality only for cards: the credit and
the debit spending of the same card are separate groups ("Nubank (crédito)",
"Nubank (débito)"). Pix, cash, boleto and Vale ignore the modality. Qt-free.
"""

from dataclasses import dataclass
from typing import Literal

from ui.dto import PaymentMethodRef
from ui.viewmodels.category_spending import SpendEntry

Modality = Literal["credit", "debit"]

_CARD_TYPE = "card"
_UNKNOWN_METHOD_LABEL = "Sem método"
_MODALITY_SUFFIX = {"credit": "crédito", "debit": "débito"}
# Stable color order of a card's groups: no modality, then credit, then debit.
_CARD_MODALITIES: tuple[Modality | None, ...] = (None, "credit", "debit")


@dataclass(frozen=True)
class PaymentGroup:
    """One slice key: a payment method and, for cards only, its modality.

    Example:
        >>> PaymentGroup(method_id=2, modality="credit")
        PaymentGroup(method_id=2, modality='credit')
    """

    method_id: int
    modality: Modality | None


def _group_of(entry: SpendEntry, card_ids: frozenset[int]) -> PaymentGroup:
    """Group of an entry; the modality only counts for card methods."""
    method_id = entry.expense.payment_method_id
    modality = entry.expense.modality if method_id in card_ids else None
    return PaymentGroup(method_id, modality)


def totals_by_payment_method(
    entries: list[SpendEntry], methods: list[PaymentMethodRef]
) -> dict[PaymentGroup, int]:
    """Sum the entry amounts per payment group.

    Example:
        >>> totals_by_payment_method(entries, methods)
        {PaymentGroup(method_id=1, modality=None): 10000}
    """
    card_ids = frozenset(m.id for m in methods if m.type == _CARD_TYPE)
    totals: dict[PaymentGroup, int] = {}
    for entry in entries:
        group = _group_of(entry, card_ids)
        totals[group] = totals.get(group, 0) + entry.amount
    return totals


def totals_by_payment_and_category(
    entries: list[SpendEntry], methods: list[PaymentMethodRef]
) -> dict[PaymentGroup, dict[int, int]]:
    """Sum the entry amounts per payment group and, inside it, per category id.

    Feeds the category dropdown of each payment-method slice.

    Example:
        >>> totals_by_payment_and_category(entries, methods)
        {PaymentGroup(method_id=1, modality=None): {10: 1500, 11: 200}}
    """
    card_ids = frozenset(m.id for m in methods if m.type == _CARD_TYPE)
    totals: dict[PaymentGroup, dict[int, int]] = {}
    for entry in entries:
        by_category = totals.setdefault(_group_of(entry, card_ids), {})
        category_id = entry.expense.category_id
        by_category[category_id] = by_category.get(category_id, 0) + entry.amount
    return totals


def payment_group_label(group: PaymentGroup, methods: list[PaymentMethodRef]) -> str:
    """Name of the group: the method name plus the card modality, if any.

    Example:
        >>> payment_group_label(PaymentGroup(2, "debit"), methods)
        'Nubank (débito)'
    """
    method = next((m for m in methods if m.id == group.method_id), None)
    if method is None:
        return _UNKNOWN_METHOD_LABEL
    if group.modality is None or method.type != _CARD_TYPE:
        return method.name
    return f"{method.name} ({_MODALITY_SUFFIX[group.modality]})"


def _ordered_groups(methods: list[PaymentMethodRef]) -> list[PaymentGroup]:
    """Every possible group, ordered by method id then modality."""
    groups: list[PaymentGroup] = []
    for method in sorted(methods, key=lambda m: m.id):
        modalities = _CARD_MODALITIES if method.type == _CARD_TYPE else (None,)
        groups.extend(PaymentGroup(method.id, modality) for modality in modalities)
    return groups


def payment_color_index(group: PaymentGroup, methods: list[PaymentMethodRef]) -> int:
    """Position of the group in the full ordered list (stable color).

    Unknown groups get the index after the last known one.
    """
    ordered = _ordered_groups(methods)
    if group not in ordered:
        return len(ordered)
    return ordered.index(group)
