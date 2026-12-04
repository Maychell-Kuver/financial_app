"""Preview text of a rateio: who pays how much, plus one part's installment plan.

Qt-free. The shares use ``split_centavos`` (remainder on the first person), the
same rule ``split_expense`` applies when the rateio is saved, so what the user
sees is what gets stored.
"""

from dataclasses import replace

from ui.dto import CardRef, ExpenseDraft
from ui.formatting import centavos_to_reais_str
from ui.viewmodels.expense_form import (
    ExpenseFormViewModel,
    render_preview_text,
    split_centavos,
)
from ui.viewmodels.expense_rateio import participant_count

_SEPARATOR = " · "


def participant_names(
    draft: ExpenseDraft, owner_name: str, debtor_names: dict[int, str]
) -> list[str]:
    """Names in saving order: the owner (when included) then each debtor.

    An id missing from ``debtor_names`` shows as ``#id`` rather than failing.
    """
    owner = [owner_name] if draft.split_include_owner else []
    debtors = [debtor_names.get(i, f"#{i}") for i in draft.split_debtor_ids]
    return owner + debtors


def render_shares(draft: ExpenseDraft, names: list[str]) -> str:
    """One 'Name R$ X' entry per participant, joined by ' · '.

    Example:
        'Maychell R$ 30,00 · Richard R$ 30,00 · Sueli R$ 30,00'
    """
    shares = split_centavos(draft.total_amount, participant_count(draft))
    return _SEPARATOR.join(
        f"{name} {centavos_to_reais_str(share)}" for name, share in zip(names, shares)
    )


def render_rateio_preview(
    draft: ExpenseDraft,
    names: list[str],
    card: CardRef | None,
    viewmodel: ExpenseFormViewModel,
) -> str:
    """Shares line followed by the installment plan of the first part."""
    if participant_count(draft) < 1 or draft.total_amount <= 0:
        return render_preview_text(viewmodel.build_preview(draft, card))
    first_share = split_centavos(draft.total_amount, participant_count(draft))[0]
    part = replace(draft, total_amount=first_share, split=False, split_debtor_ids=[])
    plan = render_preview_text(viewmodel.build_preview(part, card))
    return "\n".join([render_shares(draft, names), plan])
