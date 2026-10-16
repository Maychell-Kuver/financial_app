"""Read-side DTOs exchanged between viewmodels and views (MVVM boundary).

These dataclasses are pure in-memory data with no Qt and no SQLAlchemy. The
reference, visibility, preview and row DTOs are frozen because the view only
reads them; ``ExpenseDraft`` is the single mutable input the form fills in and
hands to ``ExpenseFormViewModel``.

Serving Requirement 2.4 (views depend only on viewmodels/DTOs) and Requirement
3.3 (reference lists exposed as plain DTOs ready for the view).
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Literal


@dataclass(frozen=True)
class PersonRef:
    """A selectable person for the form dropdowns.

    Example:
        >>> PersonRef(id=1, name="Alice")
        PersonRef(id=1, name='Alice')
    """

    id: int
    name: str


@dataclass(frozen=True)
class CategoryRef:
    """A selectable category; ``requires_debtor`` drives debtor-field visibility."""

    id: int
    name: str
    requires_debtor: bool


@dataclass(frozen=True)
class PaymentMethodRef:
    """A selectable payment method; ``type`` drives modality visibility.

    ``type`` is one of 'cash', 'pix', 'boleto' or 'card'.
    """

    id: int
    name: str
    type: str


@dataclass(frozen=True)
class CardRef:
    """A card bound to a payment method, carrying its billing due day.

    The credit preview needs ``due_day`` to roll installment due dates.
    """

    id: int
    nickname: str
    payment_method_id: int
    due_day: int


@dataclass(frozen=True)
class FieldVisibility:
    """Which optional form fields are visible for the current selection."""

    show_modality: bool  # payment method type == 'card'
    show_debtor: bool  # selected category requires a debtor


@dataclass(frozen=True)
class InstallmentPreviewLine:
    """One line of the installment preview: ordinal, amount, and due date."""

    number: int
    amount_centavos: int
    due_date: date


@dataclass(frozen=True)
class InstallmentPreview:
    """Live preview of the installment plan shown before saving.

    When ``valid`` is False, ``lines`` is empty and ``summary`` holds a
    human-readable reason the view displays instead of a parcela list.

    Example:
        >>> InstallmentPreview(valid=False, lines=(), summary="Valor inválido: 0")
        InstallmentPreview(valid=False, lines=(), summary='Valor inválido: 0')
    """

    valid: bool
    lines: tuple[InstallmentPreviewLine, ...]
    summary: str


@dataclass(frozen=True)
class ExpenseRow:
    """A read-only table row with labels already resolved for display."""

    name: str
    amount_display: str  # "R$ 1.234,56"
    payment_method_label: str
    category_label: str
    installments: int
    is_debtor_part: bool


@dataclass
class ExpenseDraft:
    """Mutable input the expense form gathers and hands to the viewmodel.

    Values arrive already converted at the view boundary: ``total_amount`` in
    centavos and dates as ``date``. Mutable on purpose — the form updates fields
    in place as the user changes selections.
    """

    name: str
    total_amount: int  # centavos
    ref_month: int
    ref_year: int
    person_id: int
    category_id: int
    payment_method_id: int
    payment_method_type: str
    total_installments: int
    purchase_date: date | None
    user_due_date: date | None  # boleto/pix/cash/débito without a purchase date
    modality: Literal["credit", "debit"] | None
    debtor_id: int | None
    split: bool
    split_debtor_ids: list[int]  # used only when split=True
    card: CardRef | None  # present when the payment method is a card


@dataclass
class SaveResult:
    """Outcome of a save attempt.

    On success: ``SaveResult(ok=True, expense_id=...)``. On failure:
    ``SaveResult(ok=False, errors=[...])`` with readable pt-BR messages.
    """

    ok: bool
    expense_id: int | None = None
    errors: list[str] = field(default_factory=list)
