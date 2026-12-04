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

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from ui.dto import CardRef, ExpenseDraft, PaymentMethodRef, SaveResult
from ui.viewmodels.expense_form import (
    ExpenseFormViewModel,
    compute_visibility,
    render_preview_text,
)
from ui.viewmodels.references import ReferenceDataViewModel
from ui.windows._expense_dialog_build import (
    MAX_INSTALLMENTS,
    DialogReferences,
    build_form,
)

from PySide6.QtWidgets import QDialog, QWidget


def _load_references(session_factory: sessionmaker[Session]) -> DialogReferences:
    """Read every dropdown reference list once in a short-lived session."""
    session = session_factory()
    try:
        references = ReferenceDataViewModel(session)
        return DialogReferences(
            people=references.people(),
            owners=references.owners(),
            debtors=references.debtors(),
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
    ) -> None:
        """Build the form from the loaded references and wire the signals."""
        super().__init__(parent)
        self._session_factory = session_factory
        self._viewmodel = ExpenseFormViewModel(session_factory)
        self._references = _load_references(session_factory)
        build_form(self, self._references)
        self._connect_signals()
        self.refresh_visibility()
        self.refresh_preview()

    def _connect_signals(self) -> None:
        """Wire field changes to visibility, preview and the OK/Cancel buttons."""
        self.payment_method_combo.currentIndexChanged.connect(self._on_fields_changed)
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
        self.button_box.accepted.connect(self.on_accept)
        self.button_box.rejected.connect(self.reject)

    def _on_fields_changed(self) -> None:
        """A payment-method change affects both visibility and the preview."""
        self.refresh_visibility()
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
        )
        form = self.form_layout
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
        self.debtor_label.setVisible(visibility.show_debtor)
        self.debtor_combo.setVisible(visibility.show_debtor)
        self._apply_installment_lock(visibility.lock_installments)

    def _apply_installment_lock(self, locked: bool) -> None:
        """Fix the installments at 1 for a Vale; restore the full range otherwise."""
        spin = self.installments_spin
        if locked:
            spin.setValue(1)
            spin.setMaximum(1)
        else:
            spin.setMaximum(MAX_INSTALLMENTS)
        spin.setEnabled(not locked)

    def refresh_preview(self) -> None:
        """Rebuild the live installment preview label from the current draft."""
        draft = self._build_draft_safe()
        if draft is None:
            self.preview_label.setText("")
            return
        if draft.recurrence_months:
            summary = self._viewmodel.build_recurrence_summary(draft, draft.card)
            self.preview_label.setText(summary)
            return
        preview = self._viewmodel.build_preview(draft, draft.card)
        self.preview_label.setText(render_preview_text(preview))

    def on_accept(self) -> None:
        """Validate and save the draft; show errors instead of crashing.

        Builds the draft from the current fields and delegates to the viewmodel.
        A conversion error at the boundary (bad money or date text) is shown in
        ``error_label`` without touching the database. On a successful save the
        dialog accepts; on ``SaveResult(ok=False)`` the errors are shown and the
        dialog stays open so the user can fix the form (Requirement 10.4).
        """
        try:
            draft = self._build_draft()
        except ValueError as error:
            self.error_label.setText(str(error))
            return
        result = self._viewmodel.save(draft)
        self._handle_result(result)

    def _handle_result(self, result: SaveResult) -> None:
        """Accept on success, otherwise surface the errors in the label."""
        if result.ok:
            self.error_label.setText("")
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
