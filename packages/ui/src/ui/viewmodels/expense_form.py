"""ExpenseFormViewModel helpers — pure decisions behind the expense form.

This module owns the Qt-free, DB-free logic the expense dialog leans on. It
starts with field visibility and will later grow preview, validation and save
behaviour (see the ui-minimal-financialapp plan). Keeping these decisions here,
as plain functions over plain DTOs, lets the view stay a thin shell and lets
the tests exercise the rules without a running Qt application or database.
"""

from dataclasses import replace
from datetime import date

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Card, Expense, Installment, Payment
from core.services.auto_payment import is_auto_paid
from core.services.due_date import (
    calculate_credit_schedule,
    due_date_for_boleto,
    due_date_for_cash_or_pix_or_debit,
)
from core.services.expense_split import split_expense
from core.services.recurrence import new_recurrence_id

from db.repositories import (
    ExpenseRepository,
    InstallmentRepository,
    PaymentRepository,
)

from ui.dto import (
    CardRef,
    ExpenseDraft,
    FieldVisibility,
    InstallmentPreview,
    InstallmentPreviewLine,
    SaveResult,
)
from ui.formatting import centavos_to_reais_str, date_to_br
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_items_form import (
    check_items_present,
    check_items_references,
    check_items_total,
    check_items_values,
    items_per_part,
    persist_items,
)
from ui.viewmodels.expense_people_check import check_people
from ui.viewmodels.expense_rateio import check_minimum_participants
from ui.viewmodels.expense_recurrence import (
    MAX_RECURRENCE_MONTHS,
    MIN_RECURRENCE_MONTHS,
    check_recurrence,
    expand_recurrence,
    is_recurring,
)

__all__ = [
    "MAX_RECURRENCE_MONTHS",
    "MIN_RECURRENCE_MONTHS",
    "ExpenseFormViewModel",
    "compute_visibility",
    "render_preview_text",
    "split_centavos",
]


# payment_method.type of a Vale; it settles on the purchase date like debit.
VOUCHER_TYPE = "voucher"
# A debt to a person: due date typed like a boleto, never paid automatically.
PERSON_DEBT_TYPE = "person_debt"
# Methods whose first due date is the one the user types (no purchase-date fallback).
_TYPED_DUE_DATE_TYPES = ("boleto", PERSON_DEBT_TYPE)


def split_centavos(total_amount: int, total_installments: int) -> list[int]:
    """Split a centavos total into installments, remainder on the first.

    base = total // n, resto = total % n; installment 1 carries base + resto and
    installments 2..n carry base, so the parts always sum back to ``total_amount``
    (Requirement 5.2, matching docs/arquitetura.md §5.3).

    Example:
        >>> split_centavos(10000, 3)
        [3334, 3333, 3333]
    """
    base, resto = divmod(total_amount, total_installments)
    return [base + resto] + [base] * (total_installments - 1)


def compute_visibility(
    payment_method_type: str,
    category_requires_debtor: bool,
    total_installments: int = 1,
    recurring: bool = False,
    editing: bool = False,
) -> FieldVisibility:
    """Decide which optional form fields the view reveals for a selection.

    The modality selector (credit vs debit) is meaningful only for card
    payments, so it shows exactly when ``payment_method_type`` is ``"card"``
    (Requirement 4.2) and stays hidden for every other type (Requirement 4.3).
    The debtor field shows exactly when the chosen category requires a debtor
    (Requirement 4.4). The function is pure — no Qt, no DB — so the decision is
    testable in isolation (Requirement 4.5).

    The value-type selector (installment vs total) shows exactly when
    ``total_installments`` is greater than 1 (Requirements 1.1, 1.2, 8.2); the
    default of 1 keeps it hidden for callers that do not pass the count.

    A Vale (``"voucher"``) spends like debit, so it has no modality selector and
    its installment count is locked at 1. A Vale and a recurring purchase both
    hide the installment rows (count, current installment, value type); only a
    recurring purchase shows the months field.

    The "Rateio" checkbox hides only while editing (an edit never reshapes the
    group). A recurring purchase keeps it: each month is split among the same
    people.

    Example:
        >>> compute_visibility("card", True)
        FieldVisibility(show_modality=True, show_debtor=True, show_value_type=False, lock_installments=False)
        >>> compute_visibility("voucher", False).lock_installments
        True
    """
    # A Vale (always 1 parcela) and a recurring purchase (each month is 1/1)
    # have no installment plan, so the whole installment block is hidden.
    no_plan = recurring or payment_method_type == VOUCHER_TYPE
    return FieldVisibility(
        show_modality=(payment_method_type == "card"),
        show_debtor=category_requires_debtor,
        show_value_type=(total_installments > 1) and not no_plan,
        lock_installments=(payment_method_type == VOUCHER_TYPE),
        show_installments=not no_plan,
        show_current_installment=not no_plan,
        show_recurrence_months=recurring,
        show_split=not editing,
        show_creditor=(payment_method_type == PERSON_DEBT_TYPE),
    )


def _invalid(reason: str) -> InstallmentPreview:
    """Build an invalid preview carrying a readable pt-BR reason (Requirement 5.4)."""
    return InstallmentPreview(valid=False, lines=(), summary=reason)


def _validation_reason(draft: ExpenseDraft) -> str | None:
    """Return a readable reason when the draft cannot be previewed, else None.

    Guards the two preview-blocking inputs named in Requirement 5.4: a
    non-positive total and fewer than one installment. The offending value is
    embedded so the view can surface a precise message.
    """
    if draft.total_amount <= 0:
        return f"Valor inválido: {draft.total_amount}. Informe um valor maior que zero."
    if draft.total_installments < 1:
        return f"Parcelas inválidas: {draft.total_installments}. Informe ao menos 1."
    if not 1 <= draft.current_installment <= draft.total_installments:
        return (
            f"Parcela atual inválida: {draft.current_installment}"
            f" de {draft.total_installments}."
            f" Informe um valor entre 1 e {draft.total_installments}."
        )
    return None


def _card_from_ref(card: CardRef) -> Card:
    """Adapt a read-side CardRef into the core Card the due-date service needs.

    Both ``closing_day`` and ``due_day`` come from the ref: the credit schedule
    needs the real closing day to pick the invoice (competence month fix).
    """
    return Card(
        payment_method_id=card.payment_method_id,
        nickname=card.nickname,
        bank=card.nickname,
        closing_day=card.closing_day,
        due_day=card.due_day,
        id=card.id,
    )


def _shift_months(start: date, step: int) -> date:
    """Return ``start`` moved ``step`` months (negative goes back), day kept <= 28.

    The day is capped at 28 so every month can hold it (no 31 -> 30 drift). A
    zero step returns the typed date untouched, as before the anchor existed.
    """
    if step == 0:
        return start
    total_month = (start.month - 1) + step
    year = start.year + total_month // 12
    month = total_month % 12 + 1
    return date(year, month, min(start.day, 28))


def _advance_months_from(start: date, count: int, anchor: int = 1) -> list[date]:
    """Return ``count`` monthly dates where installment ``anchor`` falls on ``start``.

    Used for non-credit installments (Requirement 5.3): the due date comes from
    the right due-date helper and the other parcelas step month to month,
    forward after the anchor and back before it, without inventing credit-card
    rollover rules. ``anchor`` is the installment the user is currently at.

    Example:
        >>> _advance_months_from(date(2026, 12, 8), 3, anchor=2)
        [datetime.date(2026, 11, 8), datetime.date(2026, 12, 8), datetime.date(2027, 1, 8)]
    """
    return [_shift_months(start, number - anchor) for number in range(1, count + 1)]


def _first_non_credit_due_date(draft: ExpenseDraft) -> date:
    """Resolve the first due date for boleto / pix / cash / debit (Requirement 5.3).

    Boleto takes the user-provided date; the instant methods prefer the purchase
    date and fall back to the user date. The core helpers raise ``ValueError``
    with a readable message when the required date is missing.
    """
    if draft.payment_method_type in _TYPED_DUE_DATE_TYPES:
        return due_date_for_boleto(draft.user_due_date)
    return due_date_for_cash_or_pix_or_debit(draft.purchase_date, draft.user_due_date)


def _schedule_for(
    draft: ExpenseDraft, card: CardRef | None
) -> list[tuple[date, int, int]]:
    """Return ``(due_date, reference_month, reference_year)`` per installment.

    Credit-card drafts delegate to ``calculate_credit_schedule`` (closing day
    and purchase date pick the invoice and the competence month). Every other
    method uses the matching due-date helper for the first line, advances month
    to month, and takes the competence from the due date month (Req 3.1).
    """
    # Debit on a card settles like cash/pix, so it skips the credit due_day
    # (card-management Req 8.4 / 10.6).
    is_credit_card = draft.payment_method_type == "card" and draft.modality != "debit"
    if is_credit_card and card is not None:
        core_card = _card_from_ref(card)
        schedule = calculate_credit_schedule(
            draft.purchase_date,
            draft.ref_month,
            draft.ref_year,
            draft.total_installments,
            core_card.closing_day,
            core_card.due_day,
            start_installment=draft.current_installment,
        )
        return [(s.due_date, s.reference_month, s.reference_year) for s in schedule]
    first = _first_non_credit_due_date(draft)
    dues = _advance_months_from(
        first, draft.total_installments, anchor=draft.current_installment
    )
    return [(due, due.month, due.year) for due in dues]


def _build_summary(
    lines: tuple[InstallmentPreviewLine, ...],
    value_type: str = "total",
    current_installment: int = 1,
) -> str:
    """Render the preview summary with value-type and start-from variants.

    Default: '{N}x de R$ {parcela} — 1ª em {DD/MM/YYYY}' (5.1). Installment mode
    appends '(Total: R$ X)' (6.4); a start past the first uses
    '— a partir da {N}ª em {data}' (6.6).

    Example:
        '12x de R$ 100,00 (Total: R$ 1.200,00) — a partir da 5ª em 10/02/2027'
    """
    first = lines[0]
    text = f"{len(lines)}x de {centavos_to_reais_str(first.amount_centavos)}"
    if value_type == "installment":
        # Installment mode has equal parts, so total = count × part (6.4).
        text += f" (Total: {centavos_to_reais_str(len(lines) * first.amount_centavos)})"
    if current_installment > 1:
        start = lines[current_installment - 1]
        return f"{text} — a partir da {current_installment}ª em {date_to_br(start.due_date)}"
    return f"{text} — 1ª em {date_to_br(first.due_date)}"


def _render_preview_line(line: InstallmentPreviewLine, total: int) -> str:
    """Render one line: 'N/M — R$ X — DD/MM/YYYY', marked '✓ ... (paga)' if existing."""
    base = (
        f"{line.number}/{total}"
        f" — {centavos_to_reais_str(line.amount_centavos)}"
        f" — {date_to_br(line.due_date)}"
    )
    if line.is_existing:
        return f"✓ {base} (paga)"
    return base


# Plans up to this many lines render in full; longer ones are compacted so a
# 48x purchase does not blow up the dialog.
_FULL_RENDER_MAX_LINES = 7
_VISIBLE_PENDING_LINES = 6


def _paid_summary_line(paid_count: int) -> str:
    """Return '✓ N parcelas pagas' (singular for one)."""
    if paid_count == 1:
        return "✓ 1 parcela paga"
    return f"✓ {paid_count} parcelas pagas"


def _compact_body(lines: tuple[InstallmentPreviewLine, ...]) -> list[str]:
    """Collapse paid lines and the middle of a long pending run.

    Shows a paid summary, the first pending lines, '...' and the last line.
    The '...' is skipped when every pending line fits.
    """
    total = len(lines)
    paid = [line for line in lines if line.is_existing]
    pending = [line for line in lines if not line.is_existing]
    rows = [_paid_summary_line(len(paid))] if paid else []
    if len(pending) <= _FULL_RENDER_MAX_LINES:
        return rows + [_render_preview_line(line, total) for line in pending]
    head = pending[:_VISIBLE_PENDING_LINES]
    rows += [_render_preview_line(line, total) for line in head]
    return rows + ["...", _render_preview_line(pending[-1], total)]


def render_preview_text(preview: InstallmentPreview) -> str:
    """Render a preview as multi-line text: summary + installment lines.

    Plans of up to 7 lines are shown in full. Longer plans are compacted (paid
    summary, 6 pending lines, '...', last line). Invalid previews yield only
    the reason (Requirements 6.1-6.3).

    Example:
        render_preview_text(preview) -> '12x de R$ 100,00 ...\\n1/12 — R$ 100,00 — 10/10/2026'
    """
    if not preview.valid:
        return preview.summary
    total = len(preview.lines)
    if total > _FULL_RENDER_MAX_LINES:
        rows = _compact_body(preview.lines)
    else:
        rows = [_render_preview_line(line, total) for line in preview.lines]
    return "\n".join([preview.summary, *rows])


def _check_name(draft: ExpenseDraft) -> str | None:
    """Reject an empty or whitespace-only name (Requirement 10.2)."""
    if draft.name.strip():
        return None
    return f"Nome obrigatório: {draft.name!r}. Informe um nome não vazio."


def _check_total_amount(draft: ExpenseDraft) -> str | None:
    """Reject a non-positive total, naming the offending value (Requirement 10.2)."""
    if draft.total_amount > 0:
        return None
    return (
        f"Valor inválido: {draft.total_amount}."
        " Informe um valor em centavos maior que zero."
    )


def _check_installments(draft: ExpenseDraft) -> str | None:
    """Reject fewer than one installment, naming the value (Requirement 10.2)."""
    if draft.total_installments >= 1:
        return None
    return (
        f"Parcelas inválidas: {draft.total_installments}."
        " Informe ao menos 1 parcela."
    )


def _check_current_installment(draft: ExpenseDraft) -> str | None:
    """Reject current_installment outside [1, total_installments] (Req 4.1, 4.2).

    Skipped when total_installments < 1: `_check_installments` already reports
    that case, and a range against an invalid total would double-report.
    """
    if draft.total_installments < 1:
        return None
    if 1 <= draft.current_installment <= draft.total_installments:
        return None
    return (
        f"Parcela atual inválida: {draft.current_installment}"
        f" de {draft.total_installments}."
        f" Informe um valor entre 1 e {draft.total_installments}."
    )


def _check_ref_month(draft: ExpenseDraft) -> str | None:
    """Reject a ref_month outside 1-12, naming the value (Requirement 10.2)."""
    if 1 <= draft.ref_month <= 12:
        return None
    return (
        f"Mês de referência inválido: {draft.ref_month}."
        " Informe um valor entre 1 e 12."
    )


def _has_required_date(draft: ExpenseDraft) -> bool:
    """Tell whether the draft carries the date its payment method requires.

    Boleto needs a user-provided due date; pix/cash/debit accept either a
    purchase date or a user-provided due date (Requirement 10.2, mirroring the
    due-date helpers in core).
    """
    if draft.payment_method_type in _TYPED_DUE_DATE_TYPES:
        return draft.user_due_date is not None
    return draft.purchase_date is not None or draft.user_due_date is not None


def _check_required_date(draft: ExpenseDraft) -> str | None:
    """Reject a missing required date for non-credit methods (Requirement 10.2)."""
    # Vale has its own, stricter date rule (_check_voucher_purchase_date).
    exempt = ("card", VOUCHER_TYPE)
    if draft.payment_method_type in exempt or _has_required_date(draft):
        return None
    return (
        f"Data obrigatória ausente para a forma '{draft.payment_method_type}':"
        " informe a data de compra ou a data de vencimento."
    )


def _check_creditor(draft: ExpenseDraft) -> str | None:
    """A debt to a person needs the creditor chosen."""
    if draft.payment_method_type != PERSON_DEBT_TYPE or draft.creditor_id is not None:
        return None
    return (
        f"Credor obrigatório para dívida com pessoa: recebido {draft.creditor_id!r}."
        " Selecione o credor."
    )


def _check_voucher_purchase_date(draft: ExpenseDraft) -> str | None:
    """A Vale balance depends on when the money was spent: purchase date required."""
    if draft.payment_method_type != VOUCHER_TYPE or draft.purchase_date is not None:
        return None
    return (
        f"Data de compra obrigatória para o Vale: recebido {draft.purchase_date!r}."
        " Informe a data da compra."
    )


def _check_voucher_installments(draft: ExpenseDraft) -> str | None:
    """A Vale is debited at once, so it accepts exactly one parcela."""
    if draft.payment_method_type != VOUCHER_TYPE or draft.total_installments == 1:
        return None
    return (
        f"Parcelas inválidas para o Vale: {draft.total_installments}."
        " O Vale aceita apenas 1 parcela."
    )


def _check_split(draft: ExpenseDraft) -> str | None:
    """Reject a split marked without any debtor selected (Requirement 10.2)."""
    if not draft.split or draft.split_debtor_ids:
        return None
    return (
        f"Divisão marcada sem devedores: {draft.split_debtor_ids!r}."
        " Selecione ao menos um devedor ou desmarque a divisão."
    )


# The order here is the order errors appear to the user: identity, money,
# items, plan, recurrence, period, date, split.
_VALIDATION_RULES = (
    _check_name,
    _check_total_amount,
    check_items_present,
    check_items_values,
    check_items_total,
    _check_installments,
    _check_current_installment,
    check_recurrence,
    _check_ref_month,
    _check_required_date,
    _check_creditor,
    _check_voucher_purchase_date,
    _check_voucher_installments,
    _check_split,
    check_minimum_participants,
)


def _draft_to_expense(draft: ExpenseDraft) -> Expense:
    """Map a non-split draft onto the core Expense (group_id stays None).

    Mirrors the ExpenseDraft→Expense table in design.md: modality and debtor_id
    pass through as-is (the view already set them to None when hidden), and
    group_id is None because the split path (Task 11) is the only writer of it.
    """
    return Expense(
        name=draft.name,
        total_amount=draft.total_amount,
        ref_month=draft.ref_month,
        ref_year=draft.ref_year,
        person_id=draft.person_id,
        category_id=draft.category_id,
        payment_method_id=draft.payment_method_id,
        total_installments=draft.total_installments,
        group_id=None,
        purchase_date=draft.purchase_date,
        debtor_id=draft.debtor_id,
        creditor_id=_creditor_of(draft),
        modality=draft.modality,
    )


def _creditor_of(draft: ExpenseDraft) -> int | None:
    """The creditor to store: only a person_debt expense has one."""
    if draft.payment_method_type != PERSON_DEBT_TYPE:
        return None
    return draft.creditor_id


def _register_auto_payment(
    session: Session,
    draft: ExpenseDraft,
    installment: Installment,
    line: InstallmentPreviewLine,
    allow_auto_payment: bool = True,
) -> None:
    """Pay the installment in full when its payment method settles immediately.

    The payment date is the purchase date, or the installment due date when the
    expense has none. The decision lives in ``core.services.auto_payment``.
    ``allow_auto_payment`` is False for future recurring months, which have not
    happened yet and must stay pending even on an immediate method.
    """
    if not allow_auto_payment:
        return
    paid = is_auto_paid(
        draft.payment_method_type,
        draft.modality,
        draft.total_installments,
        (line.reference_month, line.reference_year),
        (draft.ref_month, draft.ref_year),
    )
    if not paid:
        return
    PaymentRepository(session).add(
        Payment(
            installment_id=installment.id,
            date=draft.purchase_date or line.due_date,
            amount=installment.amount,
        )
    )


def _register_paid_history(
    session: Session,
    draft: ExpenseDraft,
    installment: Installment,
    line: InstallmentPreviewLine,
) -> None:
    """Pay in full an installment that predates the registration.

    Unlike ``_register_auto_payment`` this ignores the payment method rules: the
    user said these parcelas were already paid (a boleto included). The payment
    date is the purchase date, or the installment's own due date without one.
    """
    PaymentRepository(session).add(
        Payment(
            installment_id=installment.id,
            date=draft.purchase_date or line.due_date,
            amount=installment.amount,
        )
    )


def _persist_installments(
    session: Session,
    expense_id: int,
    preview: InstallmentPreview,
    draft: ExpenseDraft,
    allow_auto_payment: bool = True,
) -> None:
    """Insert one Installment per preview line, keeping the plan numbers (Req 7.2).

    Lines flagged ``is_existing`` are installments already paid before the
    expense was registered: they are stored too, each with a Payment for its
    full amount (see ``_register_paid_history``). The remaining lines follow
    ``_register_auto_payment``. Shared by the single and split paths; ``draft``
    carries the payment method, modality and reference month.
    """
    inst_repo = InstallmentRepository(session)
    for line in preview.lines:
        saved = inst_repo.add(
            Installment(
                expense_id=expense_id,
                number=line.number,
                amount=line.amount_centavos,
                due_date=line.due_date,
                reference_month=line.reference_month,
                reference_year=line.reference_year,
            )
        )
        if line.is_existing:
            _register_paid_history(session, draft, saved, line)
            continue
        _register_auto_payment(session, draft, saved, line, allow_auto_payment)


def _draft_for_part(draft: ExpenseDraft, part: Expense) -> ExpenseDraft:
    """Clone the draft so the preview reflects one split part's own amount.

    Only ``total_amount`` and ``debtor_id`` differ per sibling; ref_month,
    card and payment method are shared, so the due dates stay identical across
    parts and only the per-part centavos change (design.md: "o preview de
    parcelas por parte reusa a mesma rotina de rateio aplicada ao
    part.total_amount").
    """
    return replace(draft, total_amount=part.total_amount, debtor_id=part.debtor_id)


def _split_parts_of(draft: ExpenseDraft) -> list[Expense]:
    """The sibling expenses of a rateio draft, sharing one new ``group_id``."""
    return split_expense(
        _draft_to_expense(draft),
        draft.split_debtor_ids,
        draft.total_amount,
        include_owner=draft.split_include_owner,
    )


def _persistence_error_message(error: SQLAlchemyError) -> str:
    """Turn a database failure into a readable pt-BR message, no stack trace.

    The raw SQLAlchemy exception carries SQL, parameters and a traceback that
    must not reach the user (Requirement 10.4). We surface a fixed, friendly
    sentence instead; the technical detail stays in the logs/exception the view
    chooses to record. The ``error`` is accepted so callers can log it, but its
    text is deliberately not interpolated into the user-facing string.
    """
    return (
        "Não foi possível salvar o gasto: falha ao gravar no banco de dados."
        " Nenhuma alteração foi aplicada. Verifique os dados e tente novamente."
    )


class ExpenseFormViewModel:
    """Pure decisions plus the atomic save behind the expense form.

    The preview and validation methods stay Qt-free and DB-free and work
    without any injected factory. ``save`` is the one method that persists: it
    opens a unit of work on the injected ``session_factory`` and therefore
    requires one. The factory is optional so the view can build the viewmodel
    for preview/validation alone (Tasks 7 and 8 construct it with no args).
    """

    def __init__(self, session_factory: sessionmaker[Session] | None = None) -> None:
        """Store the optional session factory used only by ``save``."""
        self._session_factory = session_factory

    def save(self, draft: ExpenseDraft) -> SaveResult:
        """Persist a valid draft, dispatching on whether it is split.

        Validates first and returns ``SaveResult(ok=False, errors=...)`` without
        touching the database when the draft is invalid (Requirement 6.3).
        Otherwise it opens a single unit of work and commits once — the
        viewmodel owns the commit (Requirements 6.1 and 6.4). When
        ``draft.split`` is False it writes one Expense + N Installments; when
        True it writes N+1 sibling Expenses sharing one group_id, each with its
        own installments (Requirements 7.3 and 7.4).

        A database failure during persistence (e.g. a constraint violation) is
        rolled back by the unit of work and surfaced as
        ``SaveResult(ok=False, errors=[...])`` with a readable pt-BR message,
        not a leaked exception (Requirements 7.4 and 10.4).

        Raises ``ValueError`` when called without a session factory, since
        persistence has nowhere to go.
        """
        errors = self.validate(draft)
        if errors:
            return SaveResult(ok=False, errors=errors)
        if self._session_factory is None:
            raise ValueError(
                "save requires a session_factory; build ExpenseFormViewModel"
                " with the factory injected by the desktop/db layer."
            )
        people_errors = self._people_errors(draft)
        if people_errors:
            return SaveResult(ok=False, errors=people_errors)
        return self._persist(draft)

    def _people_errors(self, draft: ExpenseDraft) -> list[str]:
        """Check owner/debtor (Req 7.5, 7.7) and the items against fresh DB state.

        Reads only, no write: the owner/debtor rules and the catalog rules of a
        detailed purchase (``check_items_references``) share one short session.
        """
        assert self._session_factory is not None  # guarded by save()
        try:
            with unit_of_work(self._session_factory) as session:
                return check_people(session, draft) + check_items_references(
                    session, draft
                )
        except SQLAlchemyError as error:
            return [_persistence_error_message(error)]

    def _persist(self, draft: ExpenseDraft) -> SaveResult:
        """Dispatch persistence, converting a DB failure into a SaveResult.

        The unit of work already rolled back and re-raised (Task 9), so by the
        time a ``SQLAlchemyError`` reaches here nothing was committed — this just
        reports it as ``SaveResult(ok=False, errors=[...])`` with a readable
        message instead of leaking the exception (Requirements 7.4 and 10.4).
        The factory guard in ``save`` runs before this, so its programming-error
        ``ValueError`` is never swallowed here.
        """
        try:
            # A recurring draft goes month by month, splitting each one if asked.
            if draft.split and not is_recurring(draft):
                return self._save_split(draft)
            return self._save_single(draft)
        except SQLAlchemyError as error:
            return SaveResult(ok=False, errors=[_persistence_error_message(error)])

    def _save_single(self, draft: ExpenseDraft) -> SaveResult:
        """Persist a non-split draft as one Expense + its N Installments."""
        assert self._session_factory is not None  # guarded by save()
        if is_recurring(draft):
            return self._save_recurring(draft)
        preview = self.build_preview(draft, draft.card)
        with unit_of_work(self._session_factory) as session:
            saved = ExpenseRepository(session).add(_draft_to_expense(draft))
            expense_id = saved.id
            _persist_installments(session, expense_id, preview, draft)
            persist_items(session, expense_id, draft)
        return SaveResult(ok=True, expense_id=expense_id)

    def _save_recurring(self, draft: ExpenseDraft) -> SaveResult:
        """Persist one independent 1/1 Expense per month in a single transaction.

        Only the first occurrence may be born paid (immediate methods); later
        months have not happened yet and stay pending. Returns the first
        occurrence's id.
        """
        assert self._session_factory is not None  # guarded by save()
        first_id = 0
        recurrence_id = new_recurrence_id()  # one id links every month and part
        with unit_of_work(self._session_factory) as session:
            for step, month_draft in enumerate(expand_recurrence(draft)):
                month_id = self._persist_month(
                    session, month_draft, step == 0, recurrence_id
                )
                first_id = first_id or month_id
        return SaveResult(ok=True, expense_id=first_id)

    def _persist_month(
        self,
        session: Session,
        month_draft: ExpenseDraft,
        allow_auto_payment: bool,
        recurrence_id: int,
    ) -> int:
        """Persist one recurring month: a single expense, or its rateio parts.

        Each month of a rateio is its own group (own ``group_id``), so editing
        one month never touches the others; ``recurrence_id`` is what ties the
        months together for "delete this and the following". Returns the first
        expense id.
        """
        if month_draft.split:
            parts = [
                replace(part, recurrence_id=recurrence_id)
                for part in _split_parts_of(month_draft)
            ]
            return self._persist_parts(session, month_draft, parts, allow_auto_payment)
        preview = self.build_preview(month_draft, month_draft.card)
        expense = replace(_draft_to_expense(month_draft), recurrence_id=recurrence_id)
        saved = ExpenseRepository(session).add(expense)
        _persist_installments(session, saved.id, preview, month_draft, allow_auto_payment)
        persist_items(session, saved.id, month_draft)
        return saved.id

    def build_recurrence_summary(
        self, draft: ExpenseDraft, card: CardRef | None
    ) -> str:
        """Describe a recurring draft, or the reason it cannot be previewed.

        Example:
            '12x mensais de R$ 50,00 — de 10/11/2026 a 10/10/2027'
        """
        previews = [
            self.build_preview(month, card) for month in expand_recurrence(draft)
        ]
        invalid = next((p for p in previews if not p.valid), None)
        if invalid is not None:
            return invalid.summary
        first, last = previews[0].lines[0], previews[-1].lines[0]
        return (
            f"{len(previews)}x mensais de {centavos_to_reais_str(first.amount_centavos)}"
            f" — de {date_to_br(first.due_date)} a {date_to_br(last.due_date)}"
        )

    def _save_split(self, draft: ExpenseDraft) -> SaveResult:
        """Persist a split draft as N+1 sibling Expenses in one transaction.

        Delegates the money split to ``core.services.expense_split`` (owner at
        index 0 unless ``draft.split_include_owner`` is False; remainder on the
        first part), then persists every sibling with its own installment
        preview inside a single unit of work (Requirements 7.3, 7.4 and 6.4).
        Returns the first part's id on success.
        """
        assert self._session_factory is not None  # guarded by save()
        parts = _split_parts_of(draft)
        with unit_of_work(self._session_factory) as session:
            owner_id = self._persist_parts(session, draft, parts)
        return SaveResult(ok=True, expense_id=owner_id)

    def _persist_parts(
        self,
        session: Session,
        draft: ExpenseDraft,
        parts: list[Expense],
        allow_auto_payment: bool = True,
    ) -> int:
        """Insert every sibling part with its installments; return the first id.

        The first part is the owner's, or the first debtor's when the owner was
        left out of the rateio. ``allow_auto_payment`` is False for future
        recurring months, which stay pending even on an immediate method.
        """
        first_id = 0
        # Each part gets its own share of the items (value and quantity).
        shares = items_per_part(draft, [part.total_amount for part in parts])
        for index, part in enumerate(parts):
            saved = ExpenseRepository(session).add(part)
            part_draft = _draft_for_part(draft, part)
            part_preview = self.build_preview(part_draft, draft.card)
            _persist_installments(
                session, saved.id, part_preview, part_draft, allow_auto_payment
            )
            persist_items(session, saved.id, replace(draft, items=shares[index]))
            if index == 0:
                first_id = saved.id
        return first_id

    def validate(self, draft: ExpenseDraft) -> list[str]:
        """Return readable pt-BR errors for a draft; an empty list means valid.

        Runs each rule from design.md "Error Handling" (empty name,
        non-positive total, fewer than one installment, ref_month outside 1-12,
        a missing required date per payment method, and split marked without
        debtors) and accumulates every message so the view can block the save
        and show all problems at once (Requirements 10.2 and 6.3). Each message
        carries the offending value.

        Example:
            >>> vm = ExpenseFormViewModel()
            >>> # see tests/ui/test_validation.py for the full rule matrix
        """
        errors = (rule(draft) for rule in _VALIDATION_RULES)
        return [error for error in errors if error is not None]

    def build_preview(
        self, draft: ExpenseDraft, card: CardRef | None
    ) -> InstallmentPreview:
        """Produce the installment preview for a draft (Requirement 5).

        Returns an invalid preview with a readable reason when the inputs cannot
        be previewed (non-positive total, fewer than one installment, or a
        missing required due date). Otherwise splits the total into centavos
        (remainder on the first line, Requirement 5.2), pairs each part with its
        due date, and renders the pt-BR summary (Requirement 5.1).

        Example:
            >>> vm = ExpenseFormViewModel()
            >>> # see tests/ui/test_installment_preview.py for full scenarios
        """
        reason = _validation_reason(draft)
        if reason is not None:
            return _invalid(reason)
        try:
            schedule = _schedule_for(draft, card)
        except ValueError as exc:
            return _invalid(str(exc))
        amounts = split_centavos(draft.total_amount, draft.total_installments)
        # The full plan 1..M is always previewed; lines before current_installment
        # are flagged as already existing so save can skip them (Reqs 5.1, 5.3, 5.4).
        lines = tuple(
            InstallmentPreviewLine(
                number=i + 1,
                amount_centavos=amount,
                due_date=due,
                is_existing=(i + 1 < draft.current_installment),
                reference_month=ref_month,
                reference_year=ref_year,
            )
            for i, (amount, (due, ref_month, ref_year)) in enumerate(
                zip(amounts, schedule)
            )
        )
        summary = _build_summary(lines, draft.value_type, draft.current_installment)
        return InstallmentPreview(valid=True, lines=lines, summary=summary)
