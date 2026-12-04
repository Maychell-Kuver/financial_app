"""Rateio (shared bill) rules that do not need the database.

A rateio splits one bill equally among its participants: the owner
(``person_id``, optional) and the selected debtors. This module owns the Qt-free
decisions the form viewmodel and the dialog share: how many people take part and
whether that is enough to call it a rateio.
"""

from ui.dto import ExpenseDraft

# One person alone is not a rateio: the regular "Devedor" field covers it.
MIN_RATEIO_PARTICIPANTS = 2


def participant_count(draft: ExpenseDraft) -> int:
    """Number of people sharing the bill: the debtors plus the owner when included.

    Example:
        >>> participant_count(draft)  # owner + Richard + Sueli
        3
    """
    owner = 1 if draft.split_include_owner else 0
    return len(draft.split_debtor_ids) + owner


def check_minimum_participants(draft: ExpenseDraft) -> str | None:
    """Reject a rateio with fewer than two participants, naming the count.

    An empty debtor list is reported by ``_check_split`` already, so it is
    skipped here to avoid two messages for the same mistake.
    """
    if not draft.split or not draft.split_debtor_ids:
        return None
    count = participant_count(draft)
    if count >= MIN_RATEIO_PARTICIPANTS:
        return None
    return (
        f"Rateio exige ao menos {MIN_RATEIO_PARTICIPANTS} participantes;"
        f" recebido: {count}. Marque mais pessoas ou desmarque o rateio."
    )
