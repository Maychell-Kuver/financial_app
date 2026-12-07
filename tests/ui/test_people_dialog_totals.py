"""PeopleDialog: the "Total Dízimo" and "Total Oferta" columns (salary + Vales)."""

import os

import pytest
from PySide6.QtWidgets import QApplication
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import seed_person
from tests.ui.voucher_support import seed_voucher
from ui.windows.people_dialog import PeopleDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SessionFactory = sessionmaker[Session]
# Started long ago, so it is in force whatever today's date is.
ALWAYS_IN_FORCE = ((2020, 1, 100_000, 5),)


@pytest.fixture(autouse=True)
def _flush_pending_timers(qt_app: object) -> None:
    QApplication.processEvents()


def _headers(dialog: PeopleDialog) -> list[str]:
    return [dialog.table.horizontalHeaderItem(c).text() for c in range(dialog.table.columnCount())]


def _cells(dialog: PeopleDialog, row: int) -> list[str]:
    return [dialog.table.item(row, c).text() for c in range(dialog.table.columnCount())]


def test_headers_have_the_two_total_columns_after_the_net_salary(
    session_factory: SessionFactory,
) -> None:
    dialog = PeopleDialog(session_factory)

    assert _headers(dialog) == [
        "Nome", "Tipo", "Situação", "Salário líquido", "Total Dízimo", "Total Oferta",
    ]


def test_cells_show_salary_plus_vale_totals(session_factory: SessionFactory) -> None:
    person_id = seed_person(
        session_factory, "Sueli", gross_salary=500_000, salary_deductions=50_000,
        is_tither=True, is_offerer=True, offering_percent=10,
    )
    seed_voucher(
        session_factory, "Swile", person_id, terms=ALWAYS_IN_FORCE,
        consider_in_tithe=True, consider_in_offering=True,
    )

    dialog = PeopleDialog(session_factory)

    assert _cells(dialog, 0) == [
        # Líquido: R$ 3.360,00 do salário (já sem o dízimo/oferta do vale)
        # + R$ 1.000,00 recebidos no vale.
        "Sueli", "Membro", "Ativa", "R$ 4.360,00", "R$ 600,00", "R$ 540,00",
    ]


def test_cells_show_a_dash_when_the_person_is_not_tither_nor_offerer(
    session_factory: SessionFactory,
) -> None:
    seed_person(session_factory, "Bia", gross_salary=500_000)

    dialog = PeopleDialog(session_factory)

    assert _cells(dialog, 0)[4:] == ["—", "—"]
