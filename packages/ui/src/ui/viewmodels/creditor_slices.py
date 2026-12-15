"""Creditor slices of the Relatórios donut ("Quem devo (em aberto)").

One entry per creditor with something open in the competence month: the label,
the open amount, a stable color index and the dropdown rows (the creditor's
payment info first, then one row per open installment). Qt-free; reads through
``CreditorReportViewModel`` and the person repository.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from db.repositories import PersonRepository
from ui.dto import GroupShare
from ui.formatting import centavos_to_reais_str, date_to_br
from ui.viewmodels.category_spending import (
    format_tenths_of_percent,
    split_tenths_of_percent,
)
from ui.viewmodels.creditor_report import CreditorReportViewModel, CreditorRow

PAYMENT_INFO_PREFIX = "Como pagar: "


@dataclass(frozen=True)
class CreditorSlice:
    """A creditor's donut slice before its percentage is known."""

    label: str
    amount: int
    color_index: int
    groups: tuple[GroupShare, ...]


def creditor_slices(session: Session, year: int, month: int) -> list[CreditorSlice]:
    """Open amount per creditor in the competence month, largest first.

    Example:
        >>> creditor_slices(session, 2037, 2)[0].label
        'Matheus'
    """
    rows = CreditorReportViewModel(session).report(year, month).rows
    colors = _color_indexes(session)
    return [
        CreditorSlice(row.name, row.open_cents, colors.get(row.creditor_id, 0), _groups(row))
        for row in rows
    ]


def _color_indexes(session: Session) -> dict[int, int]:
    """Position of each creditor among all creditors by id, so colors stay put."""
    people = PersonRepository(session).list_people()
    ids = sorted(p.id for p in people if p.can_be_creditor and p.id is not None)
    return {person_id: index for index, person_id in enumerate(ids)}


def _groups(row: CreditorRow) -> tuple[GroupShare, ...]:
    """Payment-info row (when there is one) followed by the installment rows."""
    shares = split_tenths_of_percent([item.open_cents for item in row.installments])
    installments = tuple(
        GroupShare(
            f"{item.label} ({date_to_br(item.due_date)})",
            item.open_cents,
            centavos_to_reais_str(item.open_cents),
            format_tenths_of_percent(share),
            installment_id=item.installment_id,
        )
        for item, share in zip(row.installments, shares)
    )
    info = _payment_info_line(row.payment_info)
    if not info:
        return installments
    return (GroupShare(PAYMENT_INFO_PREFIX + info, 0, "", ""),) + installments


def _payment_info_line(payment_info: str) -> str:
    """The free text on one line: non-empty lines joined with " / "."""
    return " / ".join(line.strip() for line in payment_info.splitlines() if line.strip())
