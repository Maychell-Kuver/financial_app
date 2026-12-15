"""MainWindow — the master-detail shell listing a period's installments.

The window has a menu bar (``Gastos`` > "Lançar gasto"; ``Cadastros`` > "Cartões",
"Vales", "Pessoas", "Categorias", "Itens"), a ``MonthSelector`` on top and a ``QTableWidget`` of the period's
installments below. It takes an injected ``session_factory`` (defaulting to the real one from
``db.session``) so tests can bind it to a migrated engine. The window is a thin
view: it reads rows from ``InstallmentListViewModel`` and reloads whenever the
selector announces a new period — no business logic lives here.

Serves Requirement 9.1 (selector + table + action menu), 9.2 (reload on period
change), 9.5 (defaults to the current period) and 10.1 (pt-BR action label).
"""

import json
import logging
from typing import Protocol

from sqlalchemy.orm import Session, sessionmaker

from db.session import create_db_engine, create_session_factory

from ui.appearance import apply_row_stripes
from ui.dto import BulkPaymentResult, InstallmentRow
from ui.expense_filter import apply_filter, filter_options, summarize_totals
from ui.expense_grouping import GroupKey, flatten, group_key, group_rows, is_summary
from ui.expense_sort import SortState
from ui.viewmodels.expense_list import InstallmentListViewModel, RefLookup
from ui.viewmodels.installment_payment import InstallmentPaymentViewModel
from ui.viewmodels.references import ReferenceDataViewModel
from ui.widgets.bottom_nav_bar import BottomNavBar
from ui.widgets.expense_filter_bar import ExpenseFilterBar
from ui.widgets.month_selector import MonthSelector
from ui.widgets.padded_item_delegate import PaddedItemDelegate
from ui.widgets.payment_action_bar import PaymentActionBar
from ui.widgets.sort_header import SortHeaderView
from ui.windows.cards_dialog import CardsDialog
from ui.windows.categories_dialog import CategoriesDialog
from ui.windows.delete_flow import DeleteFlow, DeleteQuestions
from ui.windows._expense_form_memory import ExpenseFormMemory
from ui.windows._expense_row_text import row_texts
from ui.windows._selection_payments import SelectionPayments
from ui.windows.delete_prompts import DeletePrompts
from ui.windows.expense_dialog import ExpenseDialog
from ui.windows.items_catalog_dialog import ItemsCatalogDialog
from ui.windows._table_sorter import TableSorter
from ui.windows.people_dialog import PeopleDialog
from ui.windows.reports_page import ReportsPage
from ui.windows.vouchers_dialog import VouchersDialog

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHeaderView,
    QMainWindow,
    QMenu,
    QMessageBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class _Dialog(Protocol):
    """The slice of a dialog the window needs: a modal ``exec`` returning a code.

    ``QDialog.exec`` returns an int matching ``QDialog.DialogCode``; the window
    only reads that return value to decide whether to reload, so an injected
    test stub can satisfy this without being a real QDialog.
    """

    def exec(self) -> int: ...


class _DialogFactory(Protocol):
    """A zero-argument factory building the expense dialog on demand.

    The real factory returns an ``ExpenseDialog`` parented to the window; tests
    inject a factory returning a stub so no real modal opens under offscreen.
    """

    def __call__(self) -> _Dialog: ...


class _CardsDialogFactory(Protocol):
    """A zero-argument factory building the cards dialog on demand.

    The real factory returns a ``CardsDialog`` parented to the window; tests
    inject a factory returning a stub so no real modal opens under offscreen.
    """

    def __call__(self) -> _Dialog: ...


class _PeopleDialogFactory(Protocol):
    """A zero-argument factory building the people dialog on demand.

    The real factory returns a ``PeopleDialog`` parented to the window; tests
    inject a factory returning a stub so no real modal opens under offscreen.
    """

    def __call__(self) -> _Dialog: ...


class _CategoriesDialogFactory(Protocol):
    """A zero-argument factory building the categories dialog on demand.

    The real factory returns a ``CategoriesDialog`` parented to the window; tests
    inject a factory returning a stub so no real modal opens under offscreen.
    """

    def __call__(self) -> _Dialog: ...


class _ItemsDialogFactory(Protocol):
    """A zero-argument factory building the items catalog dialog on demand.

    The real factory returns an ``ItemsCatalogDialog`` parented to the window;
    tests inject a factory returning a stub so no real modal opens.
    """

    def __call__(self) -> _Dialog: ...


class _VouchersDialogFactory(Protocol):
    """A zero-argument factory building the Vales dialog on demand.

    The real factory returns a ``VouchersDialog`` parented to the window; tests
    inject a factory returning a stub so no real modal opens under offscreen.
    """

    def __call__(self) -> _Dialog: ...


class _EditDialogFactory(Protocol):
    """A factory building the edit dialog for one installment id.

    The real factory returns an ``ExpenseDialog`` in edit mode parented to the
    window; tests inject a factory returning a stub.
    """

    def __call__(self, installment_id: int) -> _Dialog: ...


logger = logging.getLogger(__name__)

_CARDS_FAILURE_MESSAGE = "Não foi possível abrir o cadastro de cartões."
_PEOPLE_FAILURE_MESSAGE = "Não foi possível abrir o cadastro de pessoas."
_CATEGORIES_FAILURE_MESSAGE = "Não foi possível abrir o cadastro de categorias."
_ITEMS_FAILURE_MESSAGE = "Não foi possível abrir o cadastro de itens."
_VOUCHERS_FAILURE_MESSAGE = "Não foi possível abrir o cadastro de vales."
_CARDS_FAILURE_TIMEOUT_MS = 5000
_PAYMENT_MESSAGE_TIMEOUT_MS = 5000  # "N alteradas, M ignoradas" in the status bar
_REPORTS_INDEX = 1  # position of ReportsPage in the stack / BottomNavBar tab

_COLUMN_HEADERS = (
    "Nome",
    "Parcela",
    "Valor",
    "Vencimento",
    "Forma de pagamento",
    "Categoria",
    "Pessoa",
    "Status",
)


def _default_session_factory() -> sessionmaker[Session]:
    """Build the production session factory from the app database."""
    return create_session_factory(create_db_engine())


def _build_ref_lookup(session: Session) -> RefLookup:
    """Build the id→label lookups the row mapping needs, once per reload.

    Reads the payment-method and category reference lists through the
    ReferenceDataViewModel and folds them into the id→name dicts
    ``InstallmentListViewModel`` resolves row labels from.
    """
    references = ReferenceDataViewModel(session)
    payment_methods = {ref.id: ref.name for ref in references.payment_methods()}
    category_refs = references.categories()
    categories = {ref.id: ref.name for ref in category_refs}
    debtor_required = frozenset(
        ref.id for ref in category_refs if ref.requires_debtor
    )
    return RefLookup(
        payment_methods=payment_methods,
        categories=categories,
        debtor_required_category_ids=debtor_required,
        people=references.all_people_lookup(),
    )


class MainWindow(QMainWindow):
    """The application's main window: menu bar, period selector and table.

    Reads the current period's installments through ``InstallmentListViewModel`` and
    repopulates the table on every ``period_changed``. The ``session_factory``
    is injected so tests drive a migrated database; it defaults to the real one.
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session] | None = None,
        dialog_factory: _DialogFactory | None = None,
        cards_dialog_factory: _CardsDialogFactory | None = None,
        people_dialog_factory: _PeopleDialogFactory | None = None,
        vouchers_dialog_factory: _VouchersDialogFactory | None = None,
        categories_dialog_factory: _CategoriesDialogFactory | None = None,
        edit_dialog_factory: _EditDialogFactory | None = None,
        delete_prompts: DeleteQuestions | None = None,
        items_dialog_factory: _ItemsDialogFactory | None = None,
    ) -> None:
        """Assemble the layout, wire the selector, and load the current period.

        ``dialog_factory`` is injected so tests drive the launch flow without
        opening a real modal; it defaults to building a real ``ExpenseDialog``
        parented to this window. ``cards_dialog_factory`` does the same for the
        "Cartões" action, defaulting to a real ``CardsDialog``;
        ``people_dialog_factory`` does the same for "Pessoas" (``PeopleDialog``)
        ``vouchers_dialog_factory`` for "Vales" (``VouchersDialog``) and
        ``categories_dialog_factory`` for "Categorias" (``CategoriesDialog``).
        ``edit_dialog_factory`` builds the edit dialog opened by a double click
        on a table row (an ``ExpenseDialog`` in edit mode by default).
        ``delete_prompts`` answers the "Apagar gasto" questions (real message
        boxes by default); tests inject a fake so no modal opens.
        ``items_dialog_factory`` builds the "Itens" catalog dialog
        (``ItemsCatalogDialog`` by default).
        """
        super().__init__()
        self._session_factory = session_factory or _default_session_factory()
        # Session-only: new-expense dialogs open prefilled with the last save.
        self._expense_memory = ExpenseFormMemory()
        self._dialog_factory = dialog_factory or self._default_dialog_factory
        self._cards_dialog_factory = (
            cards_dialog_factory or self._default_cards_dialog_factory
        )
        self._people_dialog_factory = (
            people_dialog_factory or self._default_people_dialog_factory
        )
        self._vouchers_dialog_factory = (
            vouchers_dialog_factory or self._default_vouchers_dialog_factory
        )
        self._categories_dialog_factory = (
            categories_dialog_factory or self._default_categories_dialog_factory
        )
        self._items_dialog_factory = (
            items_dialog_factory or self._default_items_dialog_factory
        )
        self._edit_dialog_factory = (
            edit_dialog_factory or self._default_edit_dialog_factory
        )
        self._delete_flow = DeleteFlow(
            self._session_factory, delete_prompts or DeletePrompts(self)
        )
        self._payments = InstallmentPaymentViewModel(self._session_factory)
        self.selector = MonthSelector(self)
        self.filter_bar = ExpenseFilterBar(self)
        # The loaded month's rows; the filter re-applies to them in memory.
        self._period_rows: list[InstallmentRow] = []
        # Rateios shown open; kept here so reload, filter and sort do not close them.
        self._expanded: set[GroupKey] = set()
        # Per table row: the rateio key of a summary row, else None.
        self._row_keys: list[GroupKey | None] = []
        self.delete_action = QAction("Apagar gasto", self)
        self.mark_paid_action = QAction("Marcar como paga", self)
        self.undo_paid_action = QAction("Desfazer pagamento", self)
        # Buttons above the table; they share the right-click menu's actions.
        self.payment_bar = PaymentActionBar(
            self.mark_paid_action, self.undo_paid_action, self
        )
        self.table = self._build_table()
        self._selection_payments = SelectionPayments(
            self.table,
            self._payments,
            (self.mark_paid_action, self.undo_paid_action),
            self._finish_bulk_payment,
        )
        # Header clicks sort the table; the window re-renders through the filter.
        self._sorter = TableSorter(self.table, self._refresh_table)
        self.stack = QStackedWidget(self)
        self.nav_bar = BottomNavBar(self)
        self.reports_page = ReportsPage(self._session_factory, parent=self)
        self.launch_action = QAction("Lançar gasto", self)
        self.cards_action = QAction("Cartões", self)
        self.vouchers_action = QAction("Vales", self)
        self.people_action = QAction("Pessoas", self)
        self.categories_action = QAction("Categorias", self)
        self.items_action = QAction("Itens", self)
        self._build_layout()
        self._build_menu_bar()
        self.selector.period_changed.connect(self._reload)
        self.filter_bar.filter_changed.connect(self._on_filter_changed)
        self.nav_bar.tab_selected.connect(self._show_tab)
        self.launch_action.triggered.connect(self._open_expense_dialog)
        self.table.cellClicked.connect(self._on_cell_clicked)
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)
        self.delete_action.triggered.connect(self._delete_selected_row)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.cards_action.triggered.connect(self._open_cards_dialog)
        self.vouchers_action.triggered.connect(self._open_vouchers_dialog)
        self.people_action.triggered.connect(self._open_people_dialog)
        self.categories_action.triggered.connect(self._open_categories_dialog)
        self.items_action.triggered.connect(self._open_items_dialog)
        self._reload(self.selector.selected_year(), self.selector.selected_month())

    @property
    def sort_state(self) -> SortState:
        """The columns the user chose to sort by, in priority order (() = default)."""
        return self._sorter.state

    def _default_dialog_factory(self) -> _Dialog:
        """Build the real expense dialog parented to this window."""
        return ExpenseDialog(
            self._session_factory, parent=self, memory=self._expense_memory
        )

    def _open_expense_dialog(self) -> None:
        """Launch the expense dialog; reload the table when it saves.

        Runs the (injected) dialog modally. ``ExpenseDialog`` accepts only after
        a successful save, so an Accepted result means a new expense landed and
        the current period must be re-read (Requirement 9.3, 9.4).
        """
        dialog = self._dialog_factory()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._reload(
                self.selector.selected_year(), self.selector.selected_month()
            )

    def _default_edit_dialog_factory(self, installment_id: int) -> _Dialog:
        """Build the real expense dialog in edit mode for one installment."""
        return ExpenseDialog(
            self._session_factory, parent=self, installment_id=installment_id
        )

    def _on_cell_clicked(self, row: int, _column: int) -> None:
        """Open or close the rateio of a clicked summary row; other rows ignore it.

        A double click clicks twice, so the two toggles cancel out and the
        rateio keeps its state while the edit dialog opens.
        """
        key = self._row_keys[row] if 0 <= row < len(self._row_keys) else None
        if key is None:
            return
        self._expanded.symmetric_difference_update({key})
        self._refresh_table()

    def _on_row_double_clicked(self, row: int, _column: int) -> None:
        """Open the edit dialog of the double-clicked row, whatever its column."""
        item = self.table.item(row, 0)
        installment_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not isinstance(installment_id, int):
            return
        dialog = self._edit_dialog_factory(installment_id)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._reload(
                self.selector.selected_year(), self.selector.selected_month()
            )

    def _build_context_menu(self) -> QMenu:
        """The right-click menu of a table row: pay, undo the payment, delete."""
        menu = QMenu(self.table)
        menu.addAction(self.mark_paid_action)
        menu.addAction(self.undo_paid_action)
        menu.addSeparator()
        menu.addAction(self.delete_action)
        return menu

    def _show_context_menu(self, position: QPoint) -> None:
        """Select the row under the cursor, then pop the row menu up there."""
        row = self.table.rowAt(position.y())
        if row < 0:
            return
        self._select_row_for_menu(row)
        self._build_context_menu().exec(self.table.viewport().mapToGlobal(position))

    def _select_row_for_menu(self, row: int) -> None:
        """Keep a multi-selection when right-clicking inside it; else select the row.

        The menu's pay/undo act on every selected row, so a right click on one of
        them must not drop the others.
        """
        selected = {index.row() for index in self.table.selectionModel().selectedRows()}
        if row in selected:
            return
        self.table.clearSelection()
        self.table.selectRow(row)

    def _selected_installment_id(self) -> int | None:
        """The installment id of the selected row, or None without a selection."""
        rows = self.table.selectionModel().selectedRows()
        item = self.table.item(rows[0].row(), 0) if rows else None
        found = item.data(Qt.ItemDataRole.UserRole) if item else None
        return found if isinstance(found, int) else None

    def _finish_bulk_payment(self, result: BulkPaymentResult) -> None:
        """Reload and show the counts after a batch; show the reason when it failed."""
        if not result.ok:
            QMessageBox.warning(self, "Pagamento", result.message)
            return
        self._reload(self.selector.selected_year(), self.selector.selected_month())
        self.statusBar().showMessage(result.message, _PAYMENT_MESSAGE_TIMEOUT_MS)

    def _delete_selected_row(self) -> None:
        """Run the delete questions for the selected row; reload when it changed."""
        installment_id = self._selected_installment_id()
        if installment_id is None:
            return
        if self._delete_flow.run(installment_id):
            self._reload(self.selector.selected_year(), self.selector.selected_month())

    def _default_cards_dialog_factory(self) -> _Dialog:
        """Build the real cards dialog parented to this window."""
        return CardsDialog(self._session_factory, parent=self)

    def _open_cards_dialog(self) -> None:
        """Open the cards dialog; reload the selected period once it closes.

        Cards may have changed regardless of how the dialog was dismissed, so
        any normal close reloads. If building or running the dialog raises, the
        failure is reported and no reload happens (Requirement 7.4-7.6).
        """
        try:
            self._cards_dialog_factory().exec()
        except Exception as exc:
            self._report_cards_dialog_failure(exc)
            return
        self._reload(self.selector.selected_year(), self.selector.selected_month())

    def _report_cards_dialog_failure(self, exc: Exception) -> None:
        """Log the failure as JSON and tell the user in the status bar.

        Example: ``{"event": "cards_dialog_failed", "error": "RuntimeError"}``.
        """
        logger.error(
            json.dumps({"event": "cards_dialog_failed", "error": type(exc).__name__})
        )
        self.statusBar().showMessage(
            _CARDS_FAILURE_MESSAGE, _CARDS_FAILURE_TIMEOUT_MS
        )

    def _default_vouchers_dialog_factory(self) -> _Dialog:
        """Build the real Vales dialog parented to this window."""
        return VouchersDialog(self._session_factory, parent=self)

    def _open_vouchers_dialog(self) -> None:
        """Open the Vales dialog; reload the selected period once it closes.

        Mirrors the cards action: any normal close reloads, and a failure while
        building or running the dialog is reported without reloading.
        """
        try:
            self._vouchers_dialog_factory().exec()
        except Exception as exc:
            self._report_vouchers_dialog_failure(exc)
            return
        self._reload(self.selector.selected_year(), self.selector.selected_month())

    def _report_vouchers_dialog_failure(self, exc: Exception) -> None:
        """Log the failure as JSON and tell the user in the status bar.

        Example: ``{"event": "vouchers_dialog_failed", "error": "RuntimeError"}``.
        """
        logger.error(
            json.dumps({"event": "vouchers_dialog_failed", "error": type(exc).__name__})
        )
        self.statusBar().showMessage(
            _VOUCHERS_FAILURE_MESSAGE, _CARDS_FAILURE_TIMEOUT_MS
        )

    def _default_people_dialog_factory(self) -> _Dialog:
        """Build the real people dialog parented to this window."""
        return PeopleDialog(self._session_factory, parent=self)

    def _open_people_dialog(self) -> None:
        """Open the people dialog; reload the selected period once it closes.

        People may have changed regardless of how the dialog was dismissed, so
        any normal close reloads. If building or running the dialog raises, the
        failure is reported and no reload happens (Requirement 6.12).
        """
        try:
            self._people_dialog_factory().exec()
        except Exception as exc:
            self._report_people_dialog_failure(exc)
            return
        self._reload(self.selector.selected_year(), self.selector.selected_month())

    def _report_people_dialog_failure(self, exc: Exception) -> None:
        """Log the failure as JSON and tell the user in the status bar.

        Example: ``{"event": "people_dialog_failed", "error": "RuntimeError"}``.
        """
        logger.error(
            json.dumps({"event": "people_dialog_failed", "error": type(exc).__name__})
        )
        self.statusBar().showMessage(
            _PEOPLE_FAILURE_MESSAGE, _CARDS_FAILURE_TIMEOUT_MS
        )

    def _default_categories_dialog_factory(self) -> _Dialog:
        """Build the real categories dialog parented to this window."""
        return CategoriesDialog(self._session_factory, parent=self)

    def _open_categories_dialog(self) -> None:
        """Open the categories dialog; reload the selected period once it closes.

        Renamed categories change the labels in the table, so any normal close
        reloads. A failure while building or running the dialog is reported
        without reloading.
        """
        try:
            self._categories_dialog_factory().exec()
        except Exception as exc:
            self._report_categories_dialog_failure(exc)
            return
        self._reload(self.selector.selected_year(), self.selector.selected_month())

    def _report_categories_dialog_failure(self, exc: Exception) -> None:
        """Log the failure as JSON and tell the user in the status bar.

        Example: ``{"event": "categories_dialog_failed", "error": "RuntimeError"}``.
        """
        payload = {"event": "categories_dialog_failed", "error": type(exc).__name__}
        logger.error(json.dumps(payload))
        self.statusBar().showMessage(
            _CATEGORIES_FAILURE_MESSAGE, _CARDS_FAILURE_TIMEOUT_MS
        )

    def _default_items_dialog_factory(self) -> _Dialog:
        """Build the real items catalog dialog parented to this window."""
        return ItemsCatalogDialog(self._session_factory, parent=self)

    def _open_items_dialog(self) -> None:
        """Open the items catalog; a failure is reported without crashing.

        Groups, subgroups and products are not shown in the expenses table, so
        nothing needs reloading when the dialog closes.
        """
        try:
            self._items_dialog_factory().exec()
        except Exception as exc:
            payload = {"event": "items_dialog_failed", "error": type(exc).__name__}
            logger.error(json.dumps(payload))
            self.statusBar().showMessage(_ITEMS_FAILURE_MESSAGE, _CARDS_FAILURE_TIMEOUT_MS)

    def _build_menu_bar(self) -> None:
        """Fill the menu bar: ``Gastos`` > launch; ``Cadastros`` > cards, people.

        Actions carry no shortcut on purpose (user decision); the menu order is
        the order the old bottom buttons had.
        """
        bar = self.menuBar()
        bar.addMenu("Gastos").addAction(self.launch_action)
        registers = bar.addMenu("Cadastros")
        registers.addAction(self.cards_action)
        registers.addAction(self.vouchers_action)
        registers.addAction(self.people_action)
        registers.addAction(self.categories_action)
        registers.addAction(self.items_action)

    def _build_table(self) -> QTableWidget:
        """Create the installments table with its pt-BR column headers."""
        table = QTableWidget(0, len(_COLUMN_HEADERS), self)
        table.setHorizontalHeader(SortHeaderView(table))  # paints the sort arrows
        table.setHorizontalHeaderLabels(list(_COLUMN_HEADERS))
        # A double click opens the edit dialog, so the cell's inline editor is off.
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        # Ctrl/Shift pick several rows; the status buttons act on all of them.
        table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        # Delete key and right-click both reach "Apagar gasto"; the shortcut only
        # fires while the table has focus, so typing elsewhere never deletes.
        self.delete_action.setShortcut(QKeySequence(Qt.Key.Key_Delete))
        self.delete_action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        table.addAction(self.delete_action)
        table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        # Columns fit their text (long names / payment methods were cut off);
        # the last one takes the leftover width so the table fills the window.
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        # Each cell asks for a bit of extra width so neighbouring texts don't touch.
        table.setItemDelegate(PaddedItemDelegate(table))
        apply_row_stripes(table)  # odd rows lighter than even, easier to scan
        return table

    def _build_layout(self) -> None:
        """Stack the pages (0 = Gastos, 1 = Relatórios) above the bottom nav bar."""
        expenses_page = QWidget(self)
        page_layout = QVBoxLayout(expenses_page)
        page_layout.addWidget(self.selector)
        page_layout.addWidget(self.filter_bar)
        page_layout.addWidget(self.payment_bar)
        page_layout.addWidget(self.table)
        self.stack.addWidget(expenses_page)
        self.stack.addWidget(self.reports_page)
        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)
        layout.addWidget(self.nav_bar)
        self.setCentralWidget(central)

    def _show_tab(self, index: int) -> None:
        """Switch the page; opening a page re-reads its data first."""
        if index == _REPORTS_INDEX:
            self.reports_page.reload()
        else:
            # Relatórios can pay installments; without this the table kept the
            # old "Pendente" status after coming back to Gastos.
            self._reload(self.selector.selected_year(), self.selector.selected_month())
        self.stack.setCurrentIndex(index)

    def _reload(self, year: int, month: int) -> None:
        """Reload the period's rows, keeping the chosen filter (even if empty)."""
        self._period_rows = self._rows_for_period(year, month)
        chosen = self.filter_bar.current_filter()
        self.filter_bar.set_options(filter_options(self._period_rows), chosen)
        self._refresh_table()

    def _on_filter_changed(self, _chosen: object) -> None:
        """Slot for the filter bar: refilter the loaded rows, no database read."""
        self._refresh_table()

    def _refresh_table(self) -> None:
        """Show the loaded rows that pass the filter, plus the result summary."""
        chosen = self.filter_bar.current_filter()
        visible = apply_filter(self._period_rows, chosen)
        entries = self._sorter.sort(group_rows(visible))  # a rateio is one entry
        self._fill_table(flatten(entries, self._expanded))
        total = len(group_rows(self._period_rows))
        self.filter_bar.set_result_count(len(entries), total, chosen)
        # Money comes from the parts, never the summaries, so nothing counts twice.
        self.filter_bar.set_totals(summarize_totals(visible))

    def _rows_for_period(self, year: int, month: int) -> list[InstallmentRow]:
        """Read the period's installment rows in a short-lived read session."""
        session = self._session_factory()
        try:
            refs = _build_ref_lookup(session)
            return InstallmentListViewModel(session, refs).rows_for_period(year, month)
        finally:
            session.close()

    def _fill_table(self, rows: list[InstallmentRow]) -> None:
        """Replace the table contents with the given rows."""
        self.table.setRowCount(len(rows))
        self._row_keys = [group_key(r) if is_summary(r) else None for r in rows]
        for row_index, row in enumerate(rows):
            for column_index, value in enumerate(row_texts(row, self._expanded)):
                self.table.setItem(
                    row_index, column_index, QTableWidgetItem(value)
                )
            self._tag_row(row_index, row)
        self._selection_payments.set_rows(rows)

    def _tag_row(self, row_index: int, row: InstallmentRow) -> None:
        """Store the installment id on the row's first cell for the double click."""
        first = self.table.item(row_index, 0)
        if first is not None and row.installment_id is not None:
            first.setData(Qt.ItemDataRole.UserRole, row.installment_id)
