"""Forms of the items catalog: a name form (group/subgroup) and the product form.

Both forward the raw text to ``ItemCatalogViewModel``; validation lives there.
"""

from collections.abc import Callable

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from core.services.units import FAMILIES
from db.repositories import ItemGroupRecord, ItemSubgroupRecord, ProductRecord
from ui.viewmodels.expense_items import FAMILY_LABELS
from ui.viewmodels.item_catalog import CatalogResult, ItemCatalogViewModel
from ui.windows._card_style import apply_minimum_font

# (name, group_id or None) -> outcome; group_id is None when the form has no group combo.
NameSubmit = Callable[[str, int | None], CatalogResult]


def _button_box(dialog: QDialog) -> QDialogButtonBox:
    box = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    box.button(QDialogButtonBox.StandardButton.Ok).setText("OK")
    box.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
    box.rejected.connect(dialog.reject)
    return box


def _group_combo(groups: list[ItemGroupRecord], selected: int | None) -> QComboBox:
    """Combo of the active groups (plus ``selected`` even if inactive), keyed by id."""
    combo = QComboBox()
    for group in groups:
        if group.active or group.id == selected:
            combo.addItem(group.name, group.id)
    if selected is not None and combo.findData(selected) >= 0:
        combo.setCurrentIndex(combo.findData(selected))
    return combo


class ItemNameFormDialog(QDialog):
    """Create or rename a group or subgroup (a subgroup is created inside a group).

    Example:
        >>> ItemNameFormDialog("Novo grupo", submit).windowTitle()
        'Novo grupo'
    """

    def __init__(
        self,
        title: str,
        submit: NameSubmit,
        initial_name: str = "",
        groups: list[ItemGroupRecord] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._submit = submit
        self.setWindowTitle(title)
        self.name_edit = QLineEdit(initial_name)
        self.group_combo = _group_combo(groups, None) if groups is not None else None
        self.error_label = QLabel("")
        self.button_box = _button_box(self)
        self.button_box.accepted.connect(self.on_accept)
        form = QFormLayout()
        if self.group_combo is not None:
            form.addRow("Grupo", self.group_combo)
        form.addRow("Nome", self.name_edit)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addWidget(self.button_box)
        apply_minimum_font(self)

    def on_accept(self) -> None:
        """Delegate to the viewmodel; accept on ok, else show why and stay open."""
        group_id = self.group_combo.currentData() if self.group_combo else None
        result = self._submit(self.name_edit.text(), group_id)
        if result.ok:
            self.accept()
            return
        self.error_label.setText(result.message or "")


class ProductFormDialog(QDialog):
    """Create (``product=None``) or edit a product: name, unit family, group, subgroup.

    Example:
        >>> ProductFormDialog(vm, groups, subgroups, None).windowTitle()
        'Novo produto'
    """

    def __init__(
        self,
        viewmodel: ItemCatalogViewModel,
        groups: list[ItemGroupRecord],
        subgroups: list[ItemSubgroupRecord],
        product: ProductRecord | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._viewmodel = viewmodel
        self._subgroups = subgroups
        self._product = product
        self.setWindowTitle("Novo produto" if product is None else "Editar produto")
        self._build_widgets(groups)
        self._build_layout()
        self._prefill()
        apply_minimum_font(self)

    def _build_widgets(self, groups: list[ItemGroupRecord]) -> None:
        current = self._product.group_id if self._product else None
        self.name_edit = QLineEdit()
        self.family_combo = QComboBox()
        for family in FAMILIES:
            self.family_combo.addItem(FAMILY_LABELS[family], family)
        self.group_combo = _group_combo(groups, current)
        self.subgroup_combo = QComboBox()
        self.error_label = QLabel("")
        self.button_box = _button_box(self)
        self.button_box.accepted.connect(self.on_accept)
        self.group_combo.currentIndexChanged.connect(self._refresh_subgroups)

    def _build_layout(self) -> None:
        form = QFormLayout()
        form.addRow("Nome", self.name_edit)
        form.addRow("Unidade", self.family_combo)
        form.addRow("Grupo", self.group_combo)
        form.addRow("Subgrupo", self.subgroup_combo)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addWidget(self.button_box)

    def _prefill(self) -> None:
        """Fill the stored values (edit) and list the subgroups of the group."""
        self._refresh_subgroups()
        if self._product is None:
            return
        self.name_edit.setText(self._product.name)
        self.family_combo.setCurrentIndex(self.family_combo.findData(self._product.unit_family))
        self.subgroup_combo.setCurrentIndex(self.subgroup_combo.findData(self._product.subgroup_id))

    def _refresh_subgroups(self) -> None:
        """List the subgroups of the chosen group (inactive ones only if already chosen)."""
        keep = self._product.subgroup_id if self._product else None
        group_id = self.group_combo.currentData()
        self.subgroup_combo.clear()
        for sub in self._subgroups:
            if sub.group_id == group_id and (sub.active or sub.id == keep):
                self.subgroup_combo.addItem(sub.name, sub.id)

    def on_accept(self) -> None:
        """Delegate to the viewmodel; accept on ok, else show why and stay open."""
        args = (
            self.name_edit.text(),
            self.family_combo.currentData(),
            self.group_combo.currentData(),
            self.subgroup_combo.currentData(),
        )
        if self._product is None:
            result = self._viewmodel.create_product(*args)
        else:
            result = self._viewmodel.update_product(self._product.id, *args)
        if result.ok:
            self.accept()
            return
        self.error_label.setText(result.message or "")
