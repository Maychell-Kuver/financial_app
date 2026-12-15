"""ItemsCatalogDialog — the "Itens" window: Grupos, Subgrupos and Produtos.

One tab per kind of record; the Cadastrar / Editar / Desativar / Reativar buttons
act on the current tab. The view holds no business rules: every operation goes
through ``ItemCatalogViewModel``. There is deliberately no delete action.
"""

from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import ItemGroupRecord, ItemSubgroupRecord, ProductRecord
from ui.appearance import apply_row_stripes
from ui.sorting import sorted_alphabetically
from ui.viewmodels.expense_items import FAMILY_LABELS
from ui.viewmodels.item_catalog import (
    CatalogLoadError,
    CatalogResult,
    ItemCatalogViewModel,
)
from ui.windows._card_style import apply_minimum_font
from ui.windows.item_catalog_forms import ItemNameFormDialog, ProductFormDialog

_HEADERS: tuple[list[str], ...] = (
    ["Nome", "Situação"],
    ["Grupo", "Nome", "Situação"],
    ["Nome", "Unidade", "Grupo", "Subgrupo", "Situação"],
)
_TAB_TITLES: tuple[str, ...] = ("Grupos", "Subgrupos", "Produtos")
_MIN_SIZE: tuple[int, int] = (760, 440)

Record = ItemGroupRecord | ItemSubgroupRecord | ProductRecord


def _status(active: bool) -> str:
    return "Ativo" if active else "Inativo"


def _make_table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    apply_row_stripes(table)  # same odd/even stripes as the Gastos table
    return table


def _fill(table: QTableWidget, rows: list[tuple[str, ...]]) -> None:
    """Replace the table content (this also clears the selection)."""
    table.setRowCount(0)
    table.setRowCount(len(rows))
    for index, row in enumerate(rows):
        for column, value in enumerate(row):
            table.setItem(index, column, QTableWidgetItem(value))
    table.resizeColumnsToContents()


class ItemsCatalogDialog(QDialog):
    """Tabs of groups, subgroups and products with the registration buttons.

    Example:
        >>> ItemsCatalogDialog(session_factory).tabs.tabText(0)
        'Grupos'
    """

    def __init__(
        self, session_factory: sessionmaker[Session], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._viewmodel = ItemCatalogViewModel(session_factory)
        self._groups: list[ItemGroupRecord] = []
        self._subgroups: list[ItemSubgroupRecord] = []
        self._products: list[ProductRecord] = []
        self.setWindowTitle("Itens")
        self._build_widgets()
        self._build_layout()
        self._connect_signals()
        apply_minimum_font(self)
        self.resize(*_MIN_SIZE)
        self.reload()

    def _build_widgets(self) -> None:
        self.tabs = QTabWidget()
        self.groups_table = _make_table(_HEADERS[0])
        self.subgroups_table = _make_table(_HEADERS[1])
        self.products_table = _make_table(_HEADERS[2])
        for table, title in zip(self._tables(), _TAB_TITLES):
            self.tabs.addTab(table, title)
        self.new_button = QPushButton("Cadastrar")
        self.edit_button = QPushButton("Editar")
        self.deactivate_button = QPushButton("Desativar")
        self.reactivate_button = QPushButton("Reativar")
        self.close_button = QPushButton("Fechar")
        self.status_label = QLabel("")

    def _tables(self) -> tuple[QTableWidget, QTableWidget, QTableWidget]:
        return self.groups_table, self.subgroups_table, self.products_table

    def _build_layout(self) -> None:
        buttons = QHBoxLayout()
        for button in (
            self.new_button,
            self.edit_button,
            self.deactivate_button,
            self.reactivate_button,
            self.close_button,
        ):
            buttons.addWidget(button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs)
        layout.addWidget(self.status_label)
        layout.addLayout(buttons)

    def _connect_signals(self) -> None:
        self.new_button.clicked.connect(lambda: self._open_form(None))
        self.edit_button.clicked.connect(self._on_edit)
        self.deactivate_button.clicked.connect(lambda: self._on_set_active(False))
        self.reactivate_button.clicked.connect(lambda: self._on_set_active(True))
        self.close_button.clicked.connect(self.reject)
        self.tabs.currentChanged.connect(self._update_action_buttons)
        for table in self._tables():
            table.itemSelectionChanged.connect(self._update_action_buttons)

    # --- loading -----------------------------------------------------------

    def reload(self) -> None:
        """Re-read the catalog; on failure show the message and keep the tables."""
        try:
            groups = self._viewmodel.list_groups()
            subgroups = self._viewmodel.list_subgroups()
            products = self._viewmodel.list_products()
        except CatalogLoadError as exc:
            self.status_label.setText(str(exc))
            return
        self.status_label.setText("")
        self._groups = groups
        names = {g.id: g.name for g in groups}
        self._subgroups = sorted_alphabetically(
            subgroups, label=lambda s: f"{names.get(s.group_id, '')} {s.name}"
        )
        self._products = products
        self._fill_tables(names)
        self._update_action_buttons()

    def _fill_tables(self, group_names: dict[int, str]) -> None:
        sub_names = {s.id: s.name for s in self._subgroups}
        _fill(self.groups_table, [(g.name, _status(g.active)) for g in self._groups])
        _fill(
            self.subgroups_table,
            [
                (group_names.get(s.group_id, ""), s.name, _status(s.active))
                for s in self._subgroups
            ],
        )
        _fill(
            self.products_table,
            [
                (
                    p.name,
                    FAMILY_LABELS[p.unit_family],
                    group_names.get(p.group_id, ""),
                    sub_names.get(p.subgroup_id, ""),
                    _status(p.active),
                )
                for p in self._products
            ],
        )

    # --- selection and buttons --------------------------------------------

    def selected_record(self) -> Record | None:
        """The record selected in the current tab, or None without selection."""
        index = self.tabs.currentIndex()
        records = (self._groups, self._subgroups, self._products)[index]
        rows = self._tables()[index].selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(records):
            return None
        return records[rows[0].row()]

    def _update_action_buttons(self) -> None:
        record = self.selected_record()
        self.edit_button.setEnabled(record is not None)
        self.deactivate_button.setEnabled(record is not None and record.active)
        self.reactivate_button.setEnabled(record is not None and not record.active)

    # --- actions -----------------------------------------------------------

    def _finish(self, result: CatalogResult) -> None:
        """Reload on success; otherwise show why and keep the previous state."""
        if result.ok:
            self.reload()
            return
        self.status_label.setText(result.message or "")

    def _on_set_active(self, active: bool) -> None:
        record = self.selected_record()
        if record is None:
            return
        setters = (
            self._viewmodel.set_group_active,
            self._viewmodel.set_subgroup_active,
            self._viewmodel.set_product_active,
        )
        self._finish(setters[self.tabs.currentIndex()](record.id, active))

    def _on_edit(self) -> None:
        record = self.selected_record()
        if record is not None:
            self._open_form(record)

    def _open_form(self, record: Record | None) -> None:
        """Run the form of the current tab modally and reload when accepted."""
        form = (self._group_form, self._subgroup_form, self._product_form)[
            self.tabs.currentIndex()
        ](record)
        if form.exec() == QDialog.DialogCode.Accepted:
            self.reload()

    def _group_form(self, group: ItemGroupRecord | None) -> ItemNameFormDialog:
        vm = self._viewmodel
        if group is None:
            return ItemNameFormDialog(
                "Novo grupo", lambda name, _: vm.create_group(name), parent=self
            )
        return ItemNameFormDialog(
            "Editar grupo",
            lambda name, _: vm.rename_group(group.id, name),
            group.name,
            parent=self,
        )

    def _subgroup_form(self, sub: ItemSubgroupRecord | None) -> ItemNameFormDialog:
        vm = self._viewmodel
        if sub is None:
            return ItemNameFormDialog(
                "Novo subgrupo",
                lambda name, group_id: vm.create_subgroup(group_id, name),
                groups=self._groups,
                parent=self,
            )
        return ItemNameFormDialog(
            "Editar subgrupo",
            lambda name, _: vm.rename_subgroup(sub.id, name),
            sub.name,
            parent=self,
        )

    def _product_form(self, product: ProductRecord | None) -> ProductFormDialog:
        return ProductFormDialog(
            self._viewmodel, self._groups, self._subgroups, product, parent=self
        )
