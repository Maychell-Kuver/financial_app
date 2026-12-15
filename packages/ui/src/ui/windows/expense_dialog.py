"""ExpenseDialog — the thin form that gathers an expense and saves it.

The dialog builds its reference combos from ``ReferenceDataViewModel``, reveals
the modality and debtor fields via ``compute_visibility``, previews the parcela
plan with ``ExpenseFormViewModel.build_preview`` and persists through
``ExpenseFormViewModel.save``. All rules live in the viewmodel; this module only
wires signal→viewmodel and viewmodel→widget and converts text at the boundary
with ``ui.formatting``.

Serves Requirement 4.1-4.4 (dynamic fields), 5.1 (live preview), 9.3/9.4 (save
+ let the window refresh) and 10.4 (save failures shown, never leaked as a
crash).
"""

from collections.abc import Callable
from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from core.domain import ExpenseItem
from core.services.expense_edit import EditScope

from ui.appearance import EXPENSE_DIALOG_MIN_WIDTH
from ui.dto import CardRef, ExpenseDraft, PaymentMethodRef, SaveResult
from ui.viewmodels.expense_edit import EditResult, EditTarget, ExpenseEditViewModel
from ui.viewmodels.expense_form import (
    ExpenseFormViewModel,
    compute_visibility,
    render_preview_text,
)
from ui.viewmodels.rateio_preview import (
    participant_names,
    render_rateio_preview,
    render_shares,
)
from ui.viewmodels.references import ReferenceDataViewModel
from ui.windows import edit_prompts
from ui.windows._expense_dialog_build import (
    MAX_INSTALLMENTS,
    DialogReferences,
    build_form,
)
from ui.windows._expense_dialog_items import apply_mode, set_items
from ui.windows._expense_dialog_rateio import debtor_names_of, refresh_participants
from ui.windows._expense_dialog_edit import (
    build_edit_draft,
    chosen_status,
    lock_plan_fields,
    prefill_for_edit,
)
from ui.windows._expense_form_memory import (
    ExpenseFormMemory,
    apply_form,
    capture_form,
)

from ui.windows.items_editor_dialog import ItemsEditorDialog

from PySide6.QtWidgets import QDialog, QWidget

# Opens the items window for the items chosen so far; None means it was cancelled.
ItemsEditor = Callable[[list[ExpenseItem]], list[ExpenseItem] | None]


def _load_references(session_factory: sessionmaker[Session]) -> DialogReferences:
    """Read every dropdown reference list once in a short-lived session."""
    session = session_factory()
    try:
        references = ReferenceDataViewModel(session)
        return DialogReferences(
            people=references.people(),
            owners=references.owners(),
            debtors=references.debtors(),
            creditors=references.creditors(),
            # Deactivated categories stay out of new expenses (lookups keep them).
            categories=[c for c in references.categories() if c.active],
            payment_methods=references.payment_methods(),
            cards=references.cards(),
        )
    finally:
        session.close()


class ExpenseDialog(QDialog):
    """A thin expense form delegating every rule to ExpenseFormViewModel.

    The reference combos carry each ref's id as item data, so the dialog reads a
    selection back as an id without re-querying. ``on_accept`` builds an
    ``ExpenseDraft`` and asks the viewmodel to save; on success it accepts (the
    window reloads after ``exec`` returns Accepted), on failure it shows the
    errors in ``error_label`` and keeps the dialog open (Requirement 10.4).
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        parent: QWidget | None = None,
        installment_id: int | None = None,
        confirm_all: Callable[[int], bool] | None = None,
        ask_scope: Callable[[], EditScope | None] | None = None,
        notify_skipped: Callable[[list[int]], None] | None = None,
        confirm_group: Callable[[int], bool] | None = None,
        memory: ExpenseFormMemory | None = None,
        items_editor: ItemsEditor | None = None,
    ) -> None:
        """Build the form from the loaded references and wire the signals.

        With ``installment_id`` the dialog edits that installment's expense
        instead of creating one. ``confirm_all``, ``ask_scope``,
        ``notify_skipped`` and ``confirm_group`` (the rateio warning, given the
        number of parts) replace the edit's message boxes (tests inject them so
        no modal opens); they default to the ``edit_prompts`` boxes.

        ``memory`` (owned by the window) prefills a new expense from the last
        saved one and receives each new successful save; edit mode ignores it.
        The mode (Simples/Detalhado) and the items are never remembered: a new
        dialog always opens in Simples.

        ``items_editor`` opens the "Adicionar itens" window for the items chosen
        so far and returns the new list, or None when cancelled (tests inject a
        fake so no modal opens; it defaults to ``ItemsEditorDialog``).
        """
        super().__init__(parent)
        self._session_factory = session_factory
        self._viewmodel = ExpenseFormViewModel(session_factory)
        self._references = _load_references(session_factory)
        self._installment_id = installment_id
        self._edit_target: EditTarget | None = None
        self._confirm_all = confirm_all or self._default_confirm_all
        self._ask_scope = ask_scope or self._default_ask_scope
        self._notify_skipped = notify_skipped or self._default_notify_skipped
        self._confirm_group = confirm_group or self._default_confirm_group
        self._memory = memory
        self._items: list[ExpenseItem] = []
        self._items_editor = items_editor or self._default_items_editor
        build_form(self, self._references)
        self.setMinimumWidth(EXPENSE_DIALOG_MIN_WIDTH)
        if installment_id is not None:
            self._enter_edit_mode(installment_id)
        else:
            self._restore_remembered_form()
        self._connect_signals()
        self.refresh_visibility()
        self.refresh_preview()
        if self._edit_target is not None:
            lock_plan_fields(self)

    @property
    def items(self) -> list[ExpenseItem]:
        """The items chosen so far (only used in detailed mode)."""
        return list(self._items)

    def _default_items_editor(self, items: list[ExpenseItem]) -> list[ExpenseItem] | None:
        """Run the real items window; return its items when accepted, else None."""
        editor = ItemsEditorDialog(self._session_factory, items, parent=self)
        if editor.exec() == QDialog.DialogCode.Accepted:
            return editor.items()
        return None

    def _on_items_clicked(self) -> None:
        """Open the items window; keep the previous items when it is cancelled."""
        chosen = self._items_editor(self.items)
        if chosen is None:
            return
        set_items(self, chosen)
        self.refresh_preview()

    def _enter_edit_mode(self, installment_id: int) -> None:
        """Load the clicked installment and prefill the form from it."""
        self._edit_viewmodel = ExpenseEditViewModel(self._session_factory)
        self._edit_target = self._edit_viewmodel.load(installment_id)
        prefill_for_edit(self, self._edit_target)

    def _restore_remembered_form(self) -> None:
        """Prefill a new expense from the last saved one, when there is one."""
        remembered = self._memory.recall() if self._memory else None
        if remembered is not None:
            apply_form(self, remembered)

    def _default_confirm_all(self, total_installments: int) -> bool:
        return edit_prompts.confirm_apply_to_all(self, total_installments)

    def _default_confirm_group(self, parts: int) -> bool:
        return edit_prompts.confirm_apply_to_group(self, parts)

    def _default_ask_scope(self) -> EditScope | None:
        return edit_prompts.ask_edit_scope(self)

    def _default_notify_skipped(self, numbers: list[int]) -> None:
        edit_prompts.notify_skipped(self, numbers)

    def _connect_signals(self) -> None:
        """Wire field changes to visibility, preview and the OK/Cancel buttons."""
        self.payment_method_combo.currentIndexChanged.connect(self._on_fields_changed)
        self.mode_combo.currentIndexChanged.connect(self._on_fields_changed)
        self.items_button.clicked.connect(self._on_items_clicked)
        self.category_combo.currentIndexChanged.connect(self.refresh_visibility)
        self.amount_edit.textChanged.connect(self.refresh_preview)
        # Date edits drive the competence month shown in the preview.
        self.purchase_date_edit.textChanged.connect(self.refresh_preview)
        self.due_date_edit.textChanged.connect(self.refresh_preview)
        self.installments_spin.valueChanged.connect(self._on_installments_changed)
        self.current_installment_spin.valueChanged.connect(self.refresh_preview)
        self.value_type_combo.currentIndexChanged.connect(self.refresh_preview)
        self.modality_combo.currentIndexChanged.connect(self.refresh_preview)
        self.recurring_combo.currentIndexChanged.connect(self._on_fields_changed)
        self.recurrence_months_spin.valueChanged.connect(self.refresh_preview)
        self.split_check.toggled.connect(self._on_fields_changed)
        self.split_list.itemChanged.connect(self.refresh_preview)
        self.person_combo.currentIndexChanged.connect(self._on_owner_changed)
        self.button_box.accepted.connect(self.on_accept)
        self.button_box.rejected.connect(self.reject)

    def _on_fields_changed(self) -> None:
        """A payment-method change affects both visibility and the preview."""
        self.refresh_visibility()
        self.refresh_preview()

    def _on_owner_changed(self) -> None:
        """A new owner changes who heads the rateio participant list."""
        refresh_participants(self, self._references)
        self.refresh_preview()

    def _on_installments_changed(self, total_installments: int) -> None:
        """Keep the current-installment range 1..M, then refresh the dependents."""
        spin = self.current_installment_spin
        spin.setMaximum(max(1, total_installments))
        if spin.value() > spin.maximum():
            spin.setValue(spin.maximum())
        self.refresh_visibility()
        self.refresh_preview()

    def _selected_payment_method(self) -> PaymentMethodRef | None:
        """Return the currently selected payment method ref, or None."""
        method_id = self.payment_method_combo.currentData()
        return next(
            (ref for ref in self._references.payment_methods if ref.id == method_id),
            None,
        )

    def _selected_card(self) -> CardRef | None:
        """Return the card bound to the selected payment method, or None."""
        method = self._selected_payment_method()
        if method is None:
            return None
        return next(
            (
                card
                for card in self._references.cards
                if card.payment_method_id == method.id
            ),
            None,
        )

    def _category_requires_debtor(self) -> bool:
        """Tell whether the selected category requires a debtor."""
        category_id = self.category_combo.currentData()
        return any(
            cat.id == category_id and cat.requires_debtor
            for cat in self._references.categories
        )

    def refresh_visibility(self) -> None:
        """Show or hide the modality and debtor fields for the selection."""
        method = self._selected_payment_method()
        payment_type = method.type if method is not None else ""
        visibility = compute_visibility(
            payment_type,
            self._category_requires_debtor(),
            self.installments_spin.value(),
            recurring=bool(self.recurring_combo.currentData()),
            editing=self._edit_target is not None,
        )
        form = self.form_layout
        split_on = self._apply_split_visibility(visibility.show_split)
        form.setRowVisible(self.installments_spin, visibility.show_installments)
        form.setRowVisible(
            self.current_installment_spin, visibility.show_current_installment
        )
        form.setRowVisible(
            self.recurrence_months_spin, visibility.show_recurrence_months
        )
        self.value_type_label.setVisible(visibility.show_value_type)
        self.value_type_combo.setVisible(visibility.show_value_type)
        self.modality_label.setVisible(visibility.show_modality)
        self.modality_combo.setVisible(visibility.show_modality)
        # A rateio carries its debtors in the participant list, not in this combo.
        show_debtor = visibility.show_debtor and not split_on
        self.debtor_label.setVisible(show_debtor)
        self.debtor_combo.setVisible(show_debtor)
        self.creditor_label.setVisible(visibility.show_creditor)
        self.creditor_combo.setVisible(visibility.show_creditor)
        self._apply_installment_lock(visibility.lock_installments)
        apply_mode(self)  # last: detailed mode hides the value-type selector again

    def _apply_split_visibility(self, allowed: bool) -> bool:
        """Show the Rateio rows; return whether a rateio is active.

        When it is not allowed (edit mode) the checkbox is cleared silently so a
        hidden, stale rateio never reaches the draft.
        """
        if not allowed and self.split_check.isChecked():
            self.split_check.blockSignals(True)
            self.split_check.setChecked(False)
            self.split_check.blockSignals(False)
        active = allowed and self.split_check.isChecked()
        was_shown = self.split_list.isVisibleTo(self)
        self.form_layout.setRowVisible(self.split_check, allowed)
        self.form_layout.setRowVisible(self.split_list, active)
        if was_shown != active and self.isVisible():
            self._fit_height_to_form()
        return active

    def _fit_height_to_form(self) -> None:
        """Resize to the form's preferred height, capped at the available screen.

        Runs only when the participant list appears or disappears, so the dialog
        grows to show every person and shrinks back when the rateio is unchecked.
        """
        self.layout().activate()
        height = self.sizeHint().height()
        screen = self.screen()
        if screen is not None:
            height = min(height, screen.availableGeometry().height())
        self.resize(self.width(), height)

    def _apply_installment_lock(self, locked: bool) -> None:
        """Fix the installments at 1 for a Vale; restore the full range otherwise."""
        spin = self.installments_spin
        if locked:
            spin.setValue(1)
            spin.setMaximum(1)
        else:
            spin.setMaximum(MAX_INSTALLMENTS)
        # An edit never reopens the plan size, whatever the payment method.
        spin.setEnabled(not locked and self._edit_target is None)

    def refresh_preview(self) -> None:
        """Rebuild the live installment preview label from the current draft."""
        if self._edit_target is not None:
            self.preview_label.setText("")
            return
        draft = self._build_draft_safe()
        if draft is None:
            self.preview_label.setText("")
            return
        if draft.recurrence_months:
            summary = self._viewmodel.build_recurrence_summary(draft, draft.card)
            self.preview_label.setText(self._with_shares(draft, summary))
            return
        if draft.split:
            self.preview_label.setText(self._rateio_preview_text(draft))
            return
        preview = self._viewmodel.build_preview(draft, draft.card)
        self.preview_label.setText(render_preview_text(preview))

    def _participant_names(self, draft: ExpenseDraft) -> list[str]:
        """Names of the rateio participants in saving order."""
        return participant_names(
            draft, self.person_combo.currentText(), debtor_names_of(self)
        )

    def _rateio_preview_text(self, draft: ExpenseDraft) -> str:
        """Shares per person plus the first part's installment plan."""
        names = self._participant_names(draft)
        return render_rateio_preview(draft, names, draft.card, self._viewmodel)

    def _with_shares(self, draft: ExpenseDraft, summary: str) -> str:
        """Prefix a recurrence summary with each person's monthly share (rateio)."""
        if not draft.split:
            return summary
        shares = render_shares(draft, self._participant_names(draft))
        return f"{shares}\n{summary}"

    def on_accept(self) -> None:
        """Validate and save the draft; show errors instead of crashing.

        Builds the draft from the current fields and delegates to the viewmodel.
        A conversion error at the boundary (bad money or date text) is shown in
        ``error_label`` without touching the database. On a successful save the
        dialog accepts; on ``SaveResult(ok=False)`` the errors are shown and the
        dialog stays open so the user can fix the form (Requirement 10.4).
        In edit mode it delegates to ``_accept_edit``.
        """
        if self._edit_target is not None:
            self._accept_edit(self._edit_target)
            return
        try:
            draft = self._build_draft()
        except ValueError as error:
            self.error_label.setText(str(error))
            return
        result = self._viewmodel.save(draft)
        self._handle_result(result)

    def _accept_edit(self, target: EditTarget) -> None:
        """Validate, ask the scope questions and save the edit of one installment.

        A unique payment saves straight away. For an installment plan, changes to
        expense fields ask a confirmation (they reach every installment) and
        changes to amount or due date ask the scope; cancelling either keeps the
        dialog open and writes nothing.
        """
        try:
            draft = build_edit_draft(
                self, self._references, target, self._selected_card()
            )
        except ValueError as error:
            self.error_label.setText(str(error))
            return
        assert self._installment_id is not None
        errors = self._edit_viewmodel.validate(self._installment_id, draft)
        if errors:
            self.error_label.setText("\n".join(errors))
            return
        scope = self._scope_for(target, draft)
        if scope is None:
            return
        paid = chosen_status(self, target)
        result = self._edit_viewmodel.save(self._installment_id, draft, scope, paid)
        self._handle_edit_result(result)

    def _scope_for(self, target: EditTarget, draft: ExpenseDraft) -> EditScope | None:
        """Ask what the edit needs; None means the user cancelled.

        Expense-field changes of a rateio part reach every part, so they ask the
        group confirmation (even for a unique payment) instead of the plan one.
        """
        changes = self._edit_viewmodel.classify(target, draft)
        if changes.expense_fields and not self._confirmed_expense_fields(target):
            return None
        if target.is_plan and changes.installment_fields:
            return self._ask_scope()
        return "only_this"

    def _confirmed_expense_fields(self, target: EditTarget) -> bool:
        """Ask the warning that fits the target; no warning means 'proceed'."""
        if target.group_size > 1:
            return self._confirm_group(target.group_size)
        if target.is_plan:
            return self._confirm_all(target.expense.total_installments)
        return True

    def _handle_edit_result(self, result: EditResult) -> None:
        """Accept after an edit (warning about protected installments) or show errors."""
        if not result.ok:
            self.error_label.setText("\n".join(result.errors))
            return
        self.error_label.setText("")
        if result.skipped_numbers:
            self._notify_skipped(result.skipped_numbers)
        self.accept()

    def _handle_result(self, result: SaveResult) -> None:
        """Accept on success, otherwise surface the errors in the label."""
        if result.ok:
            self.error_label.setText("")
            if self._memory is not None:
                self._memory.remember(capture_form(self))
            self.accept()
            return
        self.error_label.setText("\n".join(result.errors))

    def _build_draft_safe(self) -> ExpenseDraft | None:
        """Build the draft for the preview, swallowing boundary conversion errors."""
        try:
            return self._build_draft()
        except ValueError:
            return None

    def _build_draft(self) -> ExpenseDraft:
        """Assemble an ExpenseDraft from the current field values.

        Delegated to the builder helper so this file stays small; the helper
        reads the combos' id data, converts the money/date text through
        ``ui.formatting`` and resolves the selected card.
        """
        from ui.windows._expense_dialog_build import draft_from_dialog

        return draft_from_dialog(self, self._references, self._selected_card())
