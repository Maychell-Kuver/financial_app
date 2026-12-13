"""Rateio widgets of ExpenseDialog: the checkbox and the participant list.

Like ``_expense_dialog_build`` the functions take the dialog as first argument and
only wire widgets. The participants are the owner chosen in "Pessoa" (checked by
default) plus every active debtor; each list item stores its person id.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QFormLayout, QListWidget, QListWidgetItem

from ui.sorting import sorted_alphabetically
from ui.windows._rateio_participant_list import RateioParticipantList

if TYPE_CHECKING:
    from ui.windows._expense_dialog_build import DialogReferences
    from ui.windows.expense_dialog import ExpenseDialog

_ID_ROLE = Qt.ItemDataRole.UserRole


@dataclass(frozen=True)
class RateioFields:
    """What the participant widgets say: split on/off, debtor ids and owner flag."""

    split: bool
    debtor_ids: list[int]
    include_owner: bool


def attach_rateio_widgets(dialog: "ExpenseDialog") -> None:
    """Create the 'Rateio' checkbox and the (initially hidden) participant list."""
    dialog.split_check = QCheckBox("Dividir esta conta entre pessoas", dialog)
    # Two columns, height fitted to the people (was a 96 px list showing ~1.5).
    dialog.split_list = RateioParticipantList(dialog)


def add_rateio_rows(form: QFormLayout, dialog: "ExpenseDialog") -> None:
    """Append the checkbox row and the participants row to the form."""
    form.addRow("Rateio", dialog.split_check)
    form.addRow("Participantes", dialog.split_list)


def _items(split_list: QListWidget) -> list[QListWidgetItem]:
    """The list's items in display order."""
    return [split_list.item(row) for row in range(split_list.count())]


def _checked_ids(split_list: QListWidget) -> list[int]:
    """Person ids currently checked in the list, in display order."""
    return [
        item.data(_ID_ROLE)
        for item in _items(split_list)
        if item.checkState() == Qt.CheckState.Checked
    ]


def _add_person(
    split_list: QListWidget, person_id: int, name: str, checked: bool
) -> None:
    """Append one checkable participant keyed by person id."""
    item = QListWidgetItem(name, split_list)
    item.setData(_ID_ROLE, person_id)
    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
    state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
    item.setCheckState(state)


def refresh_participants(dialog: "ExpenseDialog", refs: "DialogReferences") -> None:
    """Rebuild the list: selected owner (checked) first, then the other debtors A-Z.

    A debtor checked before the rebuild stays checked. The owner is never listed
    twice when the same person also holds the debtor role. Signals are blocked
    so the rebuild fires no intermediate preview refresh.
    """
    owner_id = dialog.person_combo.currentData()
    keep = _checked_ids(dialog.split_list)
    dialog.split_list.blockSignals(True)
    dialog.split_list.clear()
    if owner_id is not None:
        _add_person(dialog.split_list, owner_id, dialog.person_combo.currentText(), True)
    for debtor in sorted_alphabetically(refs.debtors, label=lambda d: d.name):
        if debtor.id != owner_id:
            _add_person(dialog.split_list, debtor.id, debtor.name, debtor.id in keep)
    dialog.split_list.blockSignals(False)
    dialog.split_list.fit_height_to_people()


def rateio_fields_of(dialog: "ExpenseDialog") -> RateioFields:
    """Read the checkbox and the list; no rateio when the checkbox is off."""
    if not dialog.split_check.isChecked():
        return RateioFields(False, [], True)
    owner_id = dialog.person_combo.currentData()
    checked = _checked_ids(dialog.split_list)
    debtor_ids = [person_id for person_id in checked if person_id != owner_id]
    return RateioFields(True, debtor_ids, owner_id in checked)


def debtor_names_of(dialog: "ExpenseDialog") -> dict[int, str]:
    """Person id -> name for every item of the participant list."""
    return {item.data(_ID_ROLE): item.text() for item in _items(dialog.split_list)}
