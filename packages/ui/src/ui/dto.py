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

from core.domain import ExpenseItem


@dataclass(frozen=True)
class PersonRef:
    """A selectable person for the form dropdowns.

    ``is_tither`` / ``is_offerer`` are filled for owners (they drive which Vale
    questions the form shows); other lists leave them False.

    Example:
        >>> PersonRef(id=1, name="Alice")
        PersonRef(id=1, name='Alice', is_tither=False, is_offerer=False)
    """

    id: int
    name: str
    is_tither: bool = False
    is_offerer: bool = False


@dataclass(frozen=True)
class CategoryRef:
    """A selectable category; ``requires_debtor`` drives debtor-field visibility.

    ``active`` is False for deactivated categories: they stay in lookups (old
    expenses keep their label) but are not offered for new expenses.
    """

    id: int
    name: str
    requires_debtor: bool
    active: bool = True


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
    """A card bound to a payment method, carrying its billing days.

    The credit preview needs ``closing_day`` to pick the competence month and
    ``due_day`` to roll installment due dates.
    """

    id: int
    nickname: str
    payment_method_id: int
    due_day: int
    closing_day: int


@dataclass(frozen=True)
class FieldVisibility:
    """Which optional form fields are visible for the current selection."""

    show_modality: bool  # payment method type == 'card'
    show_debtor: bool  # selected category requires a debtor
    # total_installments > 1; defaulted so existing constructors stay valid
    show_value_type: bool = False
    # Vale spends like debit: the installment count is fixed at 1 (defaulted too)
    lock_installments: bool = False
    # Installment rows (count, current, value type) are hidden for a Vale and for
    # a recurring purchase; the months field shows only when recurring.
    show_installments: bool = True
    show_current_installment: bool = True
    show_recurrence_months: bool = False
    # The "Rateio" checkbox: hidden for a recurring purchase and while editing.
    show_split: bool = True
    # The "Credor" combo: only for a debt to a person ('person_debt').
    show_creditor: bool = False


@dataclass(frozen=True)
class InstallmentPreviewLine:
    """One line of the installment preview: ordinal, amount, and due date."""

    number: int
    amount_centavos: int
    due_date: date
    # True for installments already paid before registering (ordinal < current)
    is_existing: bool = False
    # Competence month/year; None until the credit schedule fills them in
    reference_month: int | None = None
    reference_year: int | None = None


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


@dataclass(frozen=True)
class InstallmentRow:
    """A single installment due in the selected period, for the main table.

    The listing is installment-centric (Requirement 8.1): one row per
    installment whose competence month (reference_month/reference_year) is the
    selected month, so the 4th installment of a purchase made in June shows up
    in September. The due date column still shows ``due_date``. Labels are
    already resolved;
    ``installment_label`` renders the plan position (e.g. "4/12"), and
    ``status`` is classified by ``classify_installment_status``.
    """

    name: str  # expense name
    installment_label: str  # "4/12"
    amount_display: str  # "R$ 123,45"
    due_date_display: str  # "DD/MM/YYYY"
    payment_method_label: str
    category_label: str
    status: str  # "Pago" | "Pendente" | "Vencido"
    # Debtor name, "—" (required but missing) or ""; defaulted so existing
    # constructors stay valid.
    debtor_label: str = ""
    # Row identity for the double-click edit. Excluded from equality so the
    # display value of a row stays what the existing comparisons check.
    expense_id: int | None = field(default=None, compare=False)
    installment_id: int | None = field(default=None, compare=False)
    # Real values behind the display texts, for click-to-sort ("R$ 1.000" or
    # "10/01/2027" sort wrong as text). Also outside equality.
    amount_cents: int = field(default=0, compare=False)
    due_date: date | None = field(default=None, compare=False)
    installment_number: int = field(default=0, compare=False)
    # Rateio support (see ui.expense_grouping). ``group_id`` ties the parts of one
    # rateio; ``participant_label`` is who holds the part (the owner's part has no
    # debtor, so it falls back to the owner's name); ``parts`` is filled only on
    # the synthetic summary row; ``sort_status`` is the worst status among the
    # parts, because the summary's own status text ("1 de 2 pagas") cannot be
    # ordered. All outside equality, like the identity fields above.
    group_id: int | None = field(default=None, compare=False)
    participant_label: str = field(default="", compare=False)
    parts: "tuple[InstallmentRow, ...]" = field(default=(), compare=False)
    sort_status: str = field(default="", compare=False)
    # The "Pessoa" cell: the debtor, else the owner; "—" when a debtor is
    # required but missing. Last field, defaulted, so positional callers stay valid.
    person_label: str = ""


@dataclass(frozen=True)
class SubgroupShare:
    """One item subgroup's total inside a category (percent of the category).

    Example:
        >>> SubgroupShare("Carne", 2_000, "R$ 20,00", "28,6%").label
        'Carne'
    """

    label: str
    amount_cents: int
    amount_display: str  # "R$ 20,00"
    percent_display: str  # of the category total, "28,6%"


@dataclass(frozen=True)
class GroupShare:
    """One item group's total inside a category, with its subgroups.

    ``subgroups`` is empty for the "Sem itens detalhados" row, which has
    nothing to open.

    Example:
        >>> GroupShare("Dieta", 3_000, "R$ 30,00", "42,9%").subgroups
        ()
    """

    label: str
    amount_cents: int
    amount_display: str
    percent_display: str  # of the category total
    subgroups: tuple[SubgroupShare, ...] = ()
    # Creditor grouping only: the installment this row stands for (what the
    # "Marcar paga" action pays); None for every other row.
    installment_id: int | None = None


@dataclass(frozen=True)
class CategorySlice:
    """One category's share of a month's spending, for the donut chart.

    ``color_index`` is the category's position in the full category list (by
    id), so a category keeps its color across months whatever its ranking.
    ``groups`` is the dropdown of the report by category: the item groups of
    its detailed purchases; empty when the category has none. In the report
    grouped by payment method it holds the method's categories instead (no
    subgroups); the unused salary/Vale slices have none.

    Example:
        >>> CategorySlice("Mercado", 15_000, "R$ 150,00", "100,0%", 0).category_label
        'Mercado'
    """

    category_label: str
    amount_cents: int
    amount_display: str  # "R$ 150,00"
    percent_display: str  # "45,5%"
    color_index: int
    # Explicit '#rrggbb' that wins over color_index (the unused salary/Vale blues).
    color_hex: str | None = None
    groups: tuple[GroupShare, ...] = ()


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
    # How the typed amount is interpreted; the view converts "installment" to a
    # total before building the draft. Default keeps the legacy "total" flow.
    value_type: Literal["installment", "total"] = "total"
    # Which installment the user is currently on (1 = new purchase).
    current_installment: int = 1
    # Monthly occurrences of a recurring purchase; 0 means not recurring.
    recurrence_months: int = 0
    # Rateio only: whether the owner (person_id) also holds a part. False splits
    # the bill among the debtors alone.
    split_include_owner: bool = True
    # Detailed mode: the purchase has items and ``total_amount`` is their sum.
    # In simple mode (the default) ``items`` is ignored and nothing is stored.
    detailed: bool = False
    items: list[ExpenseItem] = field(default_factory=list)
    # Debt to a person ('person_debt' only): who the user owes; ignored otherwise.
    creditor_id: int | None = None


@dataclass
class SaveResult:
    """Outcome of a save attempt.

    On success: ``SaveResult(ok=True, expense_id=...)``. On failure:
    ``SaveResult(ok=False, errors=[...])`` with readable pt-BR messages.
    """

    ok: bool
    expense_id: int | None = None
    errors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CardRow:
    """A card as listed in CardsDialog (read side).

    Example:
        >>> CardRow(1, 1, "Nubank", "Nu", 3, 10).nickname
        'Nubank'
    """

    id: int
    payment_method_id: int
    nickname: str
    bank: str
    closing_day: int
    due_day: int


@dataclass(frozen=True)
class CardFormValues:
    """Raw text typed in CardFormDialog. All four fields arrive as str.

    Example:
        >>> CardFormValues(" Nubank ", "Nu", "3", "10").due_day
        '10'
    """

    nickname: str
    bank: str
    closing_day: str
    due_day: str


CardFieldName = Literal["nickname", "bank", "closing_day", "due_day"]


@dataclass(frozen=True)
class CardFieldError:
    """A validation failure attached to one field.

    ``message`` is pt-BR and contains the received value and expected format.

    Example:
        >>> CardFieldError("bank", "Banco inválido").field
        'bank'
    """

    field: CardFieldName
    message: str


@dataclass(frozen=True)
class CardOperationResult:
    """Outcome of create/update/delete.

    ok=True  -> card_id set for create/update, None for delete.
    ok=False -> field_errors (validation, duplicate) and/or message (others).

    Example:
        >>> CardOperationResult(ok=False, message="Falha").messages
        ['Falha']
    """

    ok: bool
    card_id: int | None = None
    field_errors: tuple[CardFieldError, ...] = ()
    message: str | None = None

    @property
    def messages(self) -> list[str]:
        """Every user-facing message, field errors first, for error_label."""
        texts = [error.message for error in self.field_errors]
        if self.message is not None:
            texts.append(self.message)
        return texts


@dataclass(frozen=True)
class PersonRow:
    """A person as listed in the people dialog (read side).

    Example:
        >>> PersonRow(1, "Ana", "Membro", "Ativa", "R$ 0,00", True).type_label
        'Membro'
    """

    id: int
    name: str
    type_label: str  # e.g. "Membro", "Devedor", "Membro e Devedor", "Credor"
    status_label: str  # "Ativa" | "Inativa"
    net_salary_text: str  # via exact_centavos_to_reais_str
    active: bool
    # Salary + Vale totals; "—" when the person is not a tither / offerer.
    tithe_total_text: str = "—"
    offering_total_text: str = "—"


@dataclass(frozen=True)
class PersonFormValues:
    """Raw values typed in the person form; money and percent arrive as str.

    Example:
        >>> PersonFormValues("Ana", True, False, "1000,00", "0,00",
        ...                  False, False, "0").name
        'Ana'
    """

    name: str
    can_own: bool  # Membro: can own expenses and vouchers
    can_be_debtor: bool  # Devedor: can be named debtor of an expense
    gross_salary_text: str
    salary_deductions_text: str
    is_tither: bool
    is_offerer: bool
    offering_percent_text: str
    # Credor: someone the user owes; ``payment_info`` is free text on how to pay.
    # Defaulted so existing constructor calls stay valid.
    can_be_creditor: bool = False
    payment_info: str = ""


@dataclass(frozen=True)
class PaymentActionResult:
    """Outcome of marking an installment paid or undoing it.

    ``message`` is a pt-BR reason when ``ok`` is False.

    Example:
        >>> PaymentActionResult(ok=False, message="A parcela 3 já está paga.").ok
        False
    """

    ok: bool
    message: str = ""


@dataclass(frozen=True)
class BulkPaymentResult:
    """Outcome of paying or reopening several installments in one transaction.

    ``changed`` installments got the new status; ``skipped`` already had it.
    ``message`` is pt-BR: the counts on success, the reason on failure (then
    nothing was written).

    Example:
        >>> BulkPaymentResult(ok=True, changed=2, skipped=1, message="2 alteradas, 1 ignorada").changed
        2
    """

    ok: bool
    changed: int = 0
    skipped: int = 0
    message: str = ""


@dataclass(frozen=True)
class PersonFieldError:
    """A validation failure attached to one person form field.

    ``message`` is pt-BR: "recebido '<valor>'; esperado <formato>".

    Example:
        >>> PersonFieldError("name", "Nome vazio").field
        'name'
    """

    field: str
    message: str


@dataclass(frozen=True)
class PersonOperationResult:
    """Outcome of create/update/deactivate/reactivate.

    ok=True  -> person_id set, errors empty.
    ok=False -> errors (validation) and/or message (other failures).

    Example:
        >>> PersonOperationResult(ok=False, message="Falha").errors
        ()
    """

    ok: bool
    person_id: int | None = None
    errors: tuple[PersonFieldError, ...] = ()
    message: str | None = None


# --- Category registration --------------------------------------------------


@dataclass(frozen=True)
class CategoryRow:
    """A category as listed in the categories dialog (read side).

    ``builtin`` marks "Devem": it cannot be edited or deactivated.

    Example:
        >>> CategoryRow(1, "Devem", "Ativa", True, True).builtin
        True
    """

    id: int
    name: str
    status_label: str  # "Ativa" | "Inativa"
    active: bool
    builtin: bool


@dataclass(frozen=True)
class CategoryOperationResult:
    """Outcome of create/rename/deactivate/reactivate.

    ok=True  -> category_id set. ok=False -> pt-BR ``message`` says why.

    Example:
        >>> CategoryOperationResult(ok=False, message="Falha").category_id is None
        True
    """

    ok: bool
    category_id: int | None = None
    message: str | None = None


# --- Vale (voucher card) ----------------------------------------------------

VoucherFieldName = Literal["nickname", "owner", "amount", "recharge_day", "valid_from"]
RechargeEditMode = Literal["correct_current", "new_from_month"]


@dataclass(frozen=True)
class VoucherRow:
    """A Vale as listed in VouchersDialog (read side).

    ``amount_centavos`` and ``recharge_day`` come from the recharge term in force
    today; both are None while no term has started.

    Example:
        >>> VoucherRow(1, 4, "Alelo", 2, "Sueli", 80_000, 5).owner_name
        'Sueli'
    """

    id: int
    payment_method_id: int
    nickname: str
    owner_id: int
    owner_name: str
    amount_centavos: int | None
    recharge_day: int | None
    consider_in_tithe: bool = False
    consider_in_offering: bool = False


@dataclass(frozen=True)
class VoucherFormValues:
    """Raw values typed in the Vale form; ``owner_id`` is the chosen combo data.

    ``valid_from`` is "MM/AAAA"; it is the first month of the term created on
    create and in ``new_from_month`` edits, and ignored in ``correct_current``.

    Example:
        >>> VoucherFormValues("Alelo", 2, "800,00", "5", "12/2026").amount
        '800,00'
    """

    nickname: str
    owner_id: int | None
    amount: str
    recharge_day: str
    valid_from: str
    consider_in_tithe: bool = False
    consider_in_offering: bool = False


@dataclass(frozen=True)
class VoucherFieldError:
    """A validation failure attached to one Vale form field (pt-BR message).

    Example:
        >>> VoucherFieldError("amount", "Valor inválido").field
        'amount'
    """

    field: VoucherFieldName
    message: str


@dataclass(frozen=True)
class VoucherOperationResult:
    """Outcome of Vale create/update/delete.

    ok=True  -> voucher_id set for create/update, None for delete.
    ok=False -> field_errors (validation, duplicate, owner) and/or message.

    Example:
        >>> VoucherOperationResult(ok=False, message="Falha").messages
        ['Falha']
    """

    ok: bool
    voucher_id: int | None = None
    field_errors: tuple[VoucherFieldError, ...] = ()
    message: str | None = None

    @property
    def messages(self) -> list[str]:
        """Every user-facing message, field errors first, for error_label."""
        texts = [error.message for error in self.field_errors]
        if self.message is not None:
            texts.append(self.message)
        return texts
