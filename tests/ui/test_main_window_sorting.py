"""Click-to-sort on the main expenses table (RED-first tests).

The table opens ordered by due date. Each header click cycles that column
ascending -> descending -> out; several columns combine in click order. The
criteria survive any reload. Header texts never change (a debtor-column test
pins them), so the arrows are header icons.
"""

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Expense, Installment

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.expense_sort import (
    COL_AMOUNT,
    COL_DUE_DATE,
    COL_NAME,
    SortCriterion,
    SortDirection,
)
from ui.unit_of_work import unit_of_work
from ui.widgets.sort_header import SortMark
from ui.windows.main_window import MainWindow

ASC = SortDirection.ASC
DESC = SortDirection.DESC

# (name, cents, due date): due order is C, A, B; amount order is B, C, A.
_SEED = (
    ("A", 30_000, date(2030, 3, 20)),
    ("B", 10_000, date(2030, 3, 25)),
    ("C", 20_000, date(2030, 3, 5)),
)


def _seed(session: Session) -> None:
    owner = PersonRepository(session).add(name="Ana")
    category = CategoryRepository(session).add(name="Mercado", requires_debtor=False)
    pix = PaymentMethodRepository(session).add(name="Pix", type="pix")
    for name, cents, due in _SEED:
        expense = ExpenseRepository(session).add(
            Expense(
                name=name,
                total_amount=cents,
                ref_month=3,
                ref_year=2030,
                person_id=owner,
                category_id=category,
                payment_method_id=pix,
                total_installments=1,
            )
        )
        InstallmentRepository(session).add(
            Installment(expense_id=expense.id, number=1, amount=cents, due_date=due)
        )
    session.flush()


def _window(session_factory: sessionmaker[Session]) -> MainWindow:
    with unit_of_work(session_factory) as session:
        _seed(session)
    window = MainWindow(session_factory=session_factory)
    window.selector.year_spin.setValue(2030)
    window.selector.set_month(3)
    return window


def _names(window: MainWindow) -> list[str]:
    table = window.table
    return [table.item(r, COL_NAME).text() for r in range(table.rowCount())]


def _click(window: MainWindow, column: int) -> None:
    window.table.horizontalHeader().sectionClicked.emit(column)


def test_table_opens_ordered_by_due_date(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = _window(session_factory)

    assert _names(window) == ["C", "A", "B"]
    assert window.sort_state == ()


def test_clicking_a_column_cycles_asc_desc_default(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = _window(session_factory)

    _click(window, COL_AMOUNT)
    assert _names(window) == ["B", "C", "A"]

    _click(window, COL_AMOUNT)
    assert _names(window) == ["A", "C", "B"]

    _click(window, COL_AMOUNT)
    assert _names(window) == ["C", "A", "B"]
    assert window.sort_state == ()


def test_two_columns_combine_in_click_order(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = _window(session_factory)

    _click(window, COL_AMOUNT)
    _click(window, COL_NAME)

    assert window.sort_state == (
        SortCriterion(COL_AMOUNT, ASC),
        SortCriterion(COL_NAME, ASC),
    )
    assert _names(window) == ["B", "C", "A"]


def test_sort_survives_a_month_change_and_back(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = _window(session_factory)
    _click(window, COL_AMOUNT)

    window.selector.set_month(4)
    window.selector.set_month(3)

    assert _names(window) == ["B", "C", "A"]


def test_sort_survives_a_filter_change(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = _window(session_factory)
    _click(window, COL_AMOUNT)

    window.filter_bar.filter_changed.emit(window.filter_bar.current_filter())

    assert _names(window) == ["B", "C", "A"]


def test_row_id_tag_follows_the_reordered_row(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = _window(session_factory)
    _click(window, COL_AMOUNT)
    first = window.table.item(0, 0)
    opened: list[int] = []

    class _FakeDialog:
        def exec(self) -> int:
            return 0

    window._edit_dialog_factory = lambda installment_id: (
        opened.append(installment_id) or _FakeDialog()
    )
    window.table.cellDoubleClicked.emit(0, 0)

    assert first.text() == "B"
    assert opened == [first.data(Qt.ItemDataRole.UserRole)]
    assert isinstance(opened[0], int)


def test_header_texts_are_unchanged_by_sorting(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = _window(session_factory)
    before = _header_texts(window)

    _click(window, COL_AMOUNT)

    assert _header_texts(window) == before


def _header_texts(window: MainWindow) -> list[str]:
    table = window.table
    return [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]



def _mark(window: MainWindow, column: int) -> SortMark | None:
    return window.table.horizontalHeader().mark_for(column)


def test_default_shows_an_arrow_on_due_date_only(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = _window(session_factory)

    assert _mark(window, COL_DUE_DATE) == SortMark(ASC, None)
    assert _mark(window, COL_AMOUNT) is None


def test_arrow_changes_with_the_direction(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = _window(session_factory)

    _click(window, COL_AMOUNT)
    assert _mark(window, COL_AMOUNT) == SortMark(ASC, None)
    _click(window, COL_AMOUNT)
    assert _mark(window, COL_AMOUNT) == SortMark(DESC, None)


def test_priority_number_appears_with_more_than_one_criterion(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = _window(session_factory)

    _click(window, COL_AMOUNT)
    _click(window, COL_NAME)

    assert _mark(window, COL_AMOUNT) == SortMark(ASC, 1)
    assert _mark(window, COL_NAME) == SortMark(ASC, 2)


def test_default_arrow_disappears_when_a_criterion_is_chosen(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = _window(session_factory)

    _click(window, COL_AMOUNT)

    assert _mark(window, COL_DUE_DATE) is None


def test_marked_section_is_wider_to_fit_the_arrow(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = _window(session_factory)
    header = window.table.horizontalHeader()
    bare = QHeaderView.sectionSizeFromContents(header, COL_DUE_DATE).width()

    assert header.sectionSizeFromContents(COL_DUE_DATE).width() > bare
    assert header.sectionSizeFromContents(COL_AMOUNT).width() == (
        QHeaderView.sectionSizeFromContents(header, COL_AMOUNT).width()
    )
