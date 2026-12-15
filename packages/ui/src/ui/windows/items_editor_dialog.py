"""ItemsEditorDialog — the "Adicionar itens" window of a detailed purchase.

A small form on top adds one item at a time to the table below; the footer shows
"Total da nota", the sum of the items. Choosing a product fills the unit, group
and subgroup with the product's defaults, and the unit list follows the product's
unit family. All conversion and validation live in ``ui.viewmodels.expense_items``;
the window only moves values between widgets and the viewmodel.

Produto, Grupo and Subgrupo are editable combos that filter while typing. A
typed name that matches a stored one (ignoring case and accents) acts as picking
it; a new product name offers every unit, and a new group lists no subgroup.
On "Adicionar" the item is validated first, then the missing names are
registered in the catalog (``ItemCatalogViewModel.resolve_item_refs``).
"""

from dataclasses import replace

from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.orm import Session, sessionmaker

from core.domain import ExpenseItem
from core.services.expense_items import sum_items
from core.services.names import normalize_name
from core.services.units import FAMILIES, UNITS_BY_FAMILY
from db.repositories import ItemGroupRecord, ItemSubgroupRecord, ProductRecord
from ui.appearance import apply_row_stripes
from ui.formatting import centavos_to_reais_str
from ui.viewmodels.expense_items import build_item, describe_item, item_form_texts
from ui.viewmodels.item_catalog import CatalogLoadError, ItemCatalogViewModel
from ui.viewmodels.item_refs import ItemRefs
from ui.windows._card_style import apply_minimum_font
from ui.windows._filter_combo import enable_name_filter

_HEADERS: list[str] = ["Produto", "Quantidade", "Valor", "Grupo", "Subgrupo"]
_MIN_SIZE: tuple[int, int] = (900, 520)
_NEED_ONE_ITEM = "Adicione ao menos um item à nota."
_NEED_NAMES = "Informe o produto, o grupo e o subgrupo do item."
_ADD_TEXT = "Adicionar"
_SAVE_TEXT = "Salvar alteração"
# A new product takes its family from the unit, so every unit is offered.
_ALL_UNITS: tuple[str, ...] = tuple(u for f in FAMILIES for u in UNITS_BY_FAMILY[f])
# Placeholder ids: the item is validated before its names are resolved, so an
# invalid quantity or amount never registers anything in the catalog.
_UNRESOLVED_ID = 0
# "No group listed yet": forces the first subgroup refresh (None = new group).
_NOT_LISTED = -1


def _active_named[R: (ProductRecord, ItemGroupRecord)](records: list[R], text: str) -> R | None:
    """The active record whose name equals ``text`` ignoring case and accents."""
    key = normalize_name(text)
    if not key:
        return None
    return next((r for r in records if r.active and normalize_name(r.name) == key), None)


class ItemsEditorDialog(QDialog):
    """Add, edit and remove the items of a note; ``items()`` returns them once accepted.

    "Editar" (or a double click on a row) loads the item into the form; "Salvar
    alteração" replaces it in the same position.

    Example:
        >>> dialog = ItemsEditorDialog(session_factory, [])
        >>> dialog.total_label.text()
        'Total da nota: R$ 0,00'
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        items: list[ExpenseItem] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._items: list[ExpenseItem] = list(items or [])
        self._catalog = ItemCatalogViewModel(session_factory)
        self._listed_group_id: int | None = _NOT_LISTED
        # Position of the item being edited; None while adding.
        self._editing_row: int | None = None
        self._load_catalog()
        self.setWindowTitle("Itens da compra")
        self._build_widgets()
        self._build_layout()
        self._connect_signals()
        apply_minimum_font(self)
        self.resize(*_MIN_SIZE)
        self._on_product_changed()
        self._refresh_subgroups()
        self._refresh_table()

    # --- catalog -----------------------------------------------------------

    def _load_catalog(self) -> None:
        """Read the catalog; on failure the lists stay empty and the error shows."""
        self._load_error = ""
        try:
            self._groups: list[ItemGroupRecord] = self._catalog.list_groups()
            self._subgroups: list[ItemSubgroupRecord] = self._catalog.list_subgroups()
            self._products: list[ProductRecord] = self._catalog.list_products()
        except CatalogLoadError as exc:
            self._groups, self._subgroups, self._products = [], [], []
            self._load_error = str(exc)

    def _product(self, product_id: int) -> ProductRecord | None:
        return next((p for p in self._products if p.id == product_id), None)

    # --- widgets -----------------------------------------------------------

    def _build_widgets(self) -> None:
        self._build_entry_widgets()
        self._build_table_widgets()

    def _build_entry_widgets(self) -> None:
        self.product_combo = QComboBox()
        self.group_combo = QComboBox()
        self.subgroup_combo = QComboBox()
        self.product_filter = enable_name_filter(self.product_combo)
        self.group_filter = enable_name_filter(self.group_combo)
        self.subgroup_filter = enable_name_filter(self.subgroup_combo)
        self._fill_name_combos()
        self.quantity_edit = QLineEdit()
        self.unit_combo = QComboBox()
        self.amount_edit = QLineEdit()
        self.add_button = QPushButton(_ADD_TEXT)
        self.remove_button = QPushButton("Remover")
        self.edit_button = QPushButton("Editar")
        self.cancel_edit_button = QPushButton("Cancelar edição")
        self.cancel_edit_button.setVisible(False)  # only while an item is being edited

    def _build_table_widgets(self) -> None:
        self.table = QTableWidget(0, len(_HEADERS))
        self.table.setHorizontalHeaderLabels(_HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        apply_row_stripes(self.table)
        self.total_label = QLabel("")
        self.error_label = QLabel(self._load_error)
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.button_box.button(QDialogButtonBox.StandardButton.Ok).setText("OK")
        self.button_box.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")

    def _fill_name_combos(self) -> None:
        """List the active products and groups (signals off: callers refresh after)."""
        for combo, records in (
            (self.product_combo, self._products),
            (self.group_combo, self._groups),
        ):
            combo.blockSignals(True)
            combo.clear()
            for record in records:
                if record.active:
                    combo.addItem(record.name, record.id)
            combo.blockSignals(False)

    def _build_layout(self) -> None:
        entry = QHBoxLayout()
        for label, widget in (
            ("Produto", self.product_combo),
            ("Quantidade", self.quantity_edit),
            ("Unidade", self.unit_combo),
            ("Valor (R$)", self.amount_edit),
            ("Grupo", self.group_combo),
            ("Subgrupo", self.subgroup_combo),
        ):
            column = QVBoxLayout()
            column.addWidget(QLabel(label))
            column.addWidget(widget)
            entry.addLayout(column)
        buttons = QHBoxLayout()
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        buttons.addWidget(self.edit_button)
        buttons.addWidget(self.cancel_edit_button)
        buttons.addStretch()
        layout = QVBoxLayout(self)
        layout.addLayout(entry)
        layout.addLayout(buttons)
        layout.addWidget(self.table)
        layout.addWidget(self.total_label)
        layout.addWidget(self.error_label)
        layout.addWidget(self.button_box)

    def _connect_signals(self) -> None:
        # editTextChanged covers both picking an entry and typing a name.
        self.product_combo.editTextChanged.connect(self._on_product_changed)
        self.group_combo.editTextChanged.connect(self._refresh_subgroups)
        self.add_button.clicked.connect(self._on_add)
        self.remove_button.clicked.connect(self._on_remove)
        self.edit_button.clicked.connect(self._on_edit_clicked)
        self.cancel_edit_button.clicked.connect(self._end_edit)
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)
        self.button_box.accepted.connect(self.on_accept)
        self.button_box.rejected.connect(self.reject)

    # --- form behaviour ----------------------------------------------------

    def _on_product_changed(self) -> None:
        """Offer the product's units and start from its group and subgroup.

        A name that is not a stored product offers every unit: the new
        product's family comes from the unit chosen.
        """
        product = _active_named(self._products, self.product_combo.currentText())
        if product is None:
            self._offer_units(_ALL_UNITS)
            return
        self._offer_units(UNITS_BY_FAMILY[product.unit_family])
        self._choose(self.group_combo, product.group_id)
        self._refresh_subgroups()
        self.subgroup_combo.setCurrentIndex(self.subgroup_combo.findData(product.subgroup_id))

    def _offer_units(self, units: tuple[str, ...]) -> None:
        """List ``units``, keeping the chosen one when it is still offered."""
        listed = tuple(self.unit_combo.itemText(i) for i in range(self.unit_combo.count()))
        if listed == units:
            return
        previous = self.unit_combo.currentText()
        self.unit_combo.clear()
        self.unit_combo.addItems(list(units))
        if previous in units:
            self.unit_combo.setCurrentIndex(units.index(previous))

    @staticmethod
    def _choose(combo: QComboBox, record_id: int) -> None:
        """Select the entry of ``record_id`` and show its name (typed text included)."""
        index = combo.findData(record_id)
        if index < 0:
            return
        combo.setCurrentIndex(index)
        combo.setEditText(combo.itemText(index))

    def _refresh_subgroups(self) -> None:
        """List the active subgroups of the typed or chosen group.

        Only rebuilt when the group changes, so a subgroup being typed is kept;
        a name that is not a stored group lists no subgroup.
        """
        group = _active_named(self._groups, self.group_combo.currentText())
        group_id = group.id if group is not None else None
        if group_id == self._listed_group_id:
            return
        self._listed_group_id = group_id
        self.subgroup_combo.clear()
        for sub in self._subgroups:
            if sub.group_id == group_id and sub.active:
                self.subgroup_combo.addItem(sub.name, sub.id)

    def _typed_names(self) -> tuple[str, str, str]:
        return (
            self.product_combo.currentText(),
            self.group_combo.currentText(),
            self.subgroup_combo.currentText(),
        )

    def _on_add(self) -> None:
        """Validate the typed item, register missing names, then add the row."""
        names = self._typed_names()
        if not all(name.strip() for name in names):
            self.error_label.setText(_NEED_NAMES)
            return
        item = self._build_typed_item()
        if item is None:
            return
        result = self._catalog.resolve_item_refs(*names, item.unit_input)
        if result.refs is None:
            self.error_label.setText(result.message or "")
            return
        self._store_item(item, result.refs)

    def _build_typed_item(self) -> ExpenseItem | None:
        """The item from the typed quantity and amount; None (error shown) if invalid."""
        try:
            return build_item(
                product_id=_UNRESOLVED_ID,
                quantity_text=self.quantity_edit.text(),
                unit=self.unit_combo.currentText(),
                amount_text=self.amount_edit.text(),
                group_id=_UNRESOLVED_ID,
                subgroup_id=_UNRESOLVED_ID,
            )
        except ValueError as error:
            self.error_label.setText(str(error))
            return None

    def _store_item(self, item: ExpenseItem, refs: ItemRefs) -> None:
        """Append the item, or replace the one being edited, then refresh the window."""
        resolved = replace(
            item,
            product_id=refs.product_id,
            group_id=refs.group_id,
            subgroup_id=refs.subgroup_id,
        )
        if self._editing_row is None:
            self._items.append(resolved)
        else:
            # Keep the stored ids: the edit must update the same row, not create one.
            original = self._items[self._editing_row]
            self._items[self._editing_row] = replace(
                resolved, id=original.id, expense_id=original.expense_id
            )
        self._reload_catalog(refs)
        self.error_label.setText("")
        self._end_edit()
        self._refresh_table()

    # --- editing an item ---------------------------------------------------

    def _on_edit_clicked(self) -> None:
        """Edit the selected row; nothing happens without a selection."""
        rows = self.table.selectionModel().selectedRows()
        if rows:
            self._start_edit(rows[0].row())

    def _on_row_double_clicked(self, row: int, _column: int) -> None:
        """A double click on a row edits it, like the "Editar" button."""
        self._start_edit(row)

    def _start_edit(self, row: int) -> None:
        """Load the item of ``row`` into the form; "Adicionar" becomes "Salvar alteração"."""
        if not 0 <= row < len(self._items):
            return
        item = self._items[row]
        names = self._labels_of(item, self._names())
        self._load_name(self.product_combo, item.product_id, names[0])
        # The product's defaults were just applied: restore what this item has.
        self.unit_combo.setCurrentIndex(self.unit_combo.findText(item.unit_input))
        self._load_name(self.group_combo, item.group_id, names[1])
        self._load_name(self.subgroup_combo, item.subgroup_id, names[2])
        quantity_text, amount_text = item_form_texts(item)
        self.quantity_edit.setText(quantity_text)
        self.amount_edit.setText(amount_text)
        self._editing_row = row
        self.add_button.setText(_SAVE_TEXT)
        self.cancel_edit_button.setVisible(True)
        self.error_label.setText("")

    @staticmethod
    def _load_name(combo: QComboBox, record_id: int, name: str) -> None:
        """Show ``name`` in the combo; an inactive record (not listed) is typed in."""
        if combo.findData(record_id) >= 0:
            ItemsEditorDialog._choose(combo, record_id)
        else:
            combo.setEditText(name)

    def _end_edit(self) -> None:
        """Leave the edit mode: plain "Adicionar" and an empty quantity and amount."""
        self._editing_row = None
        self.add_button.setText(_ADD_TEXT)
        self.cancel_edit_button.setVisible(False)
        self.quantity_edit.clear()
        self.amount_edit.clear()

    def _reload_catalog(self, refs: ItemRefs) -> None:
        """Re-read the catalog (names may be new) and show the item just added."""
        self._load_catalog()
        self._fill_name_combos()
        self._listed_group_id = _NOT_LISTED
        self._choose(self.product_combo, refs.product_id)
        self._on_product_changed()
        self._choose(self.group_combo, refs.group_id)
        self._refresh_subgroups()
        self._choose(self.subgroup_combo, refs.subgroup_id)

    def _on_remove(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        del self._items[rows[0].row()]
        if self._editing_row is not None:
            self._end_edit()  # the rows moved: the edited position is no longer valid
        self._refresh_table()

    # --- table and total ---------------------------------------------------

    def _refresh_table(self) -> None:
        names = self._names()
        self.table.setRowCount(0)
        self.table.setRowCount(len(self._items))
        for row, item in enumerate(self._items):
            texts = describe_item(item, *self._labels_of(item, names))
            for column, text in enumerate(texts):
                self.table.setItem(row, column, QTableWidgetItem(text))
        self.table.resizeColumnsToContents()
        total = centavos_to_reais_str(sum_items(self._items))
        self.total_label.setText(f"Total da nota: {total}")

    def _names(self) -> tuple[dict[int, str], dict[int, str], dict[int, str]]:
        return (
            {p.id: p.name for p in self._products},
            {g.id: g.name for g in self._groups},
            {s.id: s.name for s in self._subgroups},
        )

    @staticmethod
    def _labels_of(
        item: ExpenseItem, names: tuple[dict[int, str], dict[int, str], dict[int, str]]
    ) -> tuple[str, str, str]:
        products, groups, subgroups = names
        return (
            products.get(item.product_id, f"#{item.product_id}"),
            groups.get(item.group_id, f"#{item.group_id}"),
            subgroups.get(item.subgroup_id, f"#{item.subgroup_id}"),
        )

    # --- result ------------------------------------------------------------

    def items(self) -> list[ExpenseItem]:
        """The items currently in the table, in the order they were added."""
        return list(self._items)

    def on_accept(self) -> None:
        """Accept only when the note has at least one item."""
        if not self._items:
            self.error_label.setText(_NEED_ONE_ITEM)
            return
        self.accept()
